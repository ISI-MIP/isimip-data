import json
import re
from collections import defaultdict
from uuid import UUID

from django.conf import settings
from django.db.models import Prefetch, Q
from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import Http404, get_object_or_404, redirect, render, reverse

from datacite import schema43

from isimip_data.access.utils import check_access
from isimip_data.annotations.models import Download, Figure, Reference
from isimip_data.caveats.models import Caveat

from .jsonld import get_jsonld
from .models import Dataset, File, Identifier, Resource
from .utils import render_bibtex


def metadata(request):
    query = request.GET.get('query', '').strip()

    if query:
        # try to get a uuid from the query
        try:
            uuid = UUID(query)
        except ValueError:
            uuid = None

        dataset = Dataset.objects.using('metadata').filter(Q(id=uuid) | Q(path=query)).first()
        if dataset:
            return redirect('dataset', dataset.id)

        file = File.objects.using('metadata').filter(Q(id=uuid) | Q(path=query) | Q(checksum=query)).first()
        if file:
            return redirect('file', file.id)

        raise Http404

    return render(
        request,
        'metadata/metadata.html',
        {
            'title': 'Metadata',
            'example_file': File.objects.using('metadata').first(),
        },
    )


def dataset(request, pk=None, path=None):
    queryset_datasets = Dataset.objects.using('metadata')
    queryset_files = File.objects.using('metadata')

    queryset = queryset_datasets.prefetch_related(
        Prefetch('links', queryset=queryset_datasets),
        Prefetch(
            'files',
            queryset=queryset_files.prefetch_related(
                Prefetch('links', queryset=queryset_files),
                Prefetch('datasets', queryset=queryset_datasets.prefetch_related('files')),
            ),
        ),
    )

    if pk is not None:
        obj = get_object_or_404(queryset, id=pk)
    elif path is not None:
        obj = get_object_or_404(queryset, path=path)
    else:
        raise RuntimeError('Either pk or path need to be provided')

    try:
        return HttpResponseRedirect(reverse('dataset', args=[str(obj.target.id)]), status=303)
    except Dataset.DoesNotExist:
        pass

    versions = Dataset.objects.using('metadata').filter(path=obj.path).order_by('-version')

    caveats = Caveat.objects.filter(datasets__contains=[obj.id]).public(request.user)

    if versions:
        caveats_datasets = list(versions.exclude(id=obj.id).values_list('id', flat=True))
        caveats_versions = Caveat.objects.exclude(datasets__contains=[obj.id]).filter(
            datasets__overlap=caveats_datasets
        )
    else:
        caveats_versions = None

    return render(
        request,
        'metadata/dataset.html',
        {
            'title': f'Dataset {obj.name}',
            'dataset': obj,
            'versions': versions,
            'public_version': versions.exclude(id=obj.id).filter(public=True).first(),
            'figures': Figure.objects.filter(annotations__datasets__contains=[obj.id]),
            'downloads': Download.objects.filter(annotations__datasets__contains=[obj.id]),
            'references': Reference.objects.filter(annotations__datasets__contains=[obj.id]),
            'caveats': caveats,
            'caveats_versions': caveats_versions,
            'has_access': check_access(request, obj.path),
            'json_ld': get_jsonld(request, obj),
        },
    )


def file(request, pk=None, path=None):
    queryset_datasets = Dataset.objects.using('metadata')
    queryset_files = File.objects.using('metadata')

    queryset = queryset_files.prefetch_related(
        Prefetch('links', queryset=queryset_files),
        Prefetch(
            'datasets',
            queryset=queryset_datasets.prefetch_related(
                Prefetch('links', queryset=queryset_datasets),
            ),
        ),
    )

    if pk is not None:
        obj = get_object_or_404(queryset, id=pk)
    elif path is not None:
        obj = get_object_or_404(queryset, path=path)
    else:
        raise RuntimeError('Either pk or path need to be provided')

    try:
        return HttpResponseRedirect(reverse('file', args=[str(obj.target.id)]), status=303)
    except File.DoesNotExist:
        pass

    versions = File.objects.using('metadata').filter(path=obj.path).order_by('-version')

    datasets = list(obj.datasets.values_list('id', flat=True))
    caveats = Caveat.objects.filter(datasets__overlap=datasets).public(request.user)

    if versions:
        caveats_datasets = list(versions.exclude(id=obj.id).values_list('datasets', flat=True))
        caveats_versions = Caveat.objects.exclude(datasets__overlap=datasets).filter(datasets__overlap=caveats_datasets)
    else:
        caveats_versions = None

    return render(
        request,
        'metadata/file.html',
        {
            'title': f'File {obj.name}',
            'file': obj,
            'parents': obj.datasets,
            'versions': versions,
            'public_version': versions.exclude(id=obj.id).filter(datasets__public=True).first(),
            'caveats': caveats,
            'caveats_versions': caveats_versions,
            'has_access': check_access(request, obj.path),
            'json_ld': get_jsonld(request, obj),
        },
    )


def resources(request):
    return render(
        request,
        'metadata/resources.html',
        {
            'title': 'DOI',
            'count': Resource.objects.using('metadata').count(),
        },
    )


def resource(request, pk=None, doi=None):
    queryset = Resource.objects.using('metadata')

    if pk is not None:
        resource = get_object_or_404(queryset, pk=pk)
    elif doi is not None:
        resource = get_object_or_404(queryset, doi=doi)

    preferred_type = request.get_preferred_type(['text/html', 'application/xml', 'application/json'])
    if preferred_type == 'application/xml':
        return resource_xml(request, doi=resource.doi)
    if preferred_type == 'application/json':
        return resource_json(request, doi=resource.doi)

    references = defaultdict(list)
    if resource.datacite is not None:
        for identifier in resource.datacite.get('relatedIdentifiers', []):
            if identifier.get('relationType') in [
                'IsNewVersionOf',
                'IsPreviousVersionOf',
                'IsDocumentedBy',
                'Cites',
                'IsDerivedFrom',
            ]:
                references[identifier.get('relationType')].append(identifier)
            else:
                references['Other'].append(identifier)

    caveats = Caveat.objects.filter(resources__contains=[str(resource.id)]).public(request.user)
    count = resource.datasets.count()
    datasets = resource.datasets.prefetch_related('links').order_by('path')[: settings.METADATA_RESOURCE_MAX_DATASETS]

    match = re.search(r'\b(10\.\d+/ISIMIP\.\d+)', doi)
    if match:
        doi_root = match.group(1)
        versions = Resource.objects.using('metadata').filter(doi__startswith=doi_root).order_by('-created')
    else:
        versions = None

    return render(
        request,
        'metadata/resource.html',
        {
            'title': f'DOI {resource.doi}',
            'resource': resource,
            'versions': versions,
            'references': references,
            'caveats': caveats,
            'datasets': datasets,
            'count': count,
            'search_url': request.build_absolute_uri(reverse('search')) + 'query/' + resource.doi + '/',
            'json_ld': get_jsonld(request, resource),
        },
    )


def resource_bibtex(request, doi=None):
    resource = get_object_or_404(Resource.objects.using('metadata'), doi=doi)
    bibtex = render_bibtex(resource)
    response = HttpResponse(bibtex, content_type='application/x-bibtex')
    response['Content-Disposition'] = f'filename="{doi}.bib"'
    return response


def resource_xml(request, doi=None):
    resource = get_object_or_404(Resource.objects.using('metadata'), doi=doi)

    # fix relatedIdentifiers for missing relatedIdentifier fields
    if resource.datacite is not None and 'relatedIdentifiers' in resource.datacite:
        resource.datacite['relatedIdentifiers'] = [
            related_identifier
            for related_identifier in resource.datacite['relatedIdentifiers']
            if related_identifier.get('relatedIdentifier') is not None
        ]

    xml_string = schema43.tostring(resource.datacite)
    response = HttpResponse(xml_string, content_type='application/xml')
    response['Content-Disposition'] = f'filename="{doi}.xml"'
    return response


def resource_json(request, doi=None):
    resource = get_object_or_404(Resource.objects.using('metadata'), doi=doi)
    json_string = json.dumps(resource.datacite, indent=2)
    response = HttpResponse(json_string, content_type='application/json')
    response['Content-Disposition'] = f'filename="{doi}.json"'
    return response


def identifiers(request):
    return render(
        request,
        'metadata/identifiers.html',
        {'title': 'Identifiers', 'identifiers': Identifier.objects.using('metadata').all()},
    )


def identifier(request, identifier=None):
    identifier_instance = get_object_or_404(Identifier.objects.using('metadata'), identifier=identifier)
    return render(
        request,
        'metadata/identifier.html',
        {
            'title': 'Identifiers',
            'identifier': identifier_instance,
            'histogram': Dataset.objects.using('metadata').histogram(identifier),
        },
    )
