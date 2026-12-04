import React from 'react'
import PropTypes from 'prop-types'

const Resource = ({ resource, all }) => (
  <div className="card mb-2">
    <div className="card-body">
      <h4 className="d-flex align-items-center mb-2">
        <a className="d-block" href={resource.resource_url} target="_blank" rel="noreferrer">
          {resource.title_with_version}
        </a>
        {
          all && (
            resource.new_version ? (
              <div className="badge rounded-pill border border-secondary text-secondary ms-2">previous</div>
            ) : (
              <div className="badge rounded-pill border border-orange text-orange ms-2">current</div>
            )
          )
        }
      </h4>
      <div className="row mb-1">
        <div className="col-sm-8">
          {
            resource.paths.map((path, pathIndex) => (
              <div key={pathIndex}>
                <code>{path}</code>
              </div>
            ))
          }
        </div>
        <div className="col-sm-4 d-flex align-items-start">
          <a className="d-block doi-link me-auto" href={resource.doi_url} target="_blank" rel="noreferrer">
            {resource.doi_url}
          </a>
          <button type="button" className="link copy-to-clipboard lh-1" title="Copy DOI to clipboard">
            <span className="material-symbols-rounded material-symbols-rounded-sm symbols-copy">content_copy</span>
            <code className="d-none">{resource.doi_url}</code>
          </button>
        </div>
      </div>
      <div className="text-muted">
        <p className="me-auto mb-0">
          {
            resource.created_display && (
              <>This DOI was first created on {resource.created_display}.</>
            )
          }
          {
            resource.updated_display && resource.created_display != resource.updated_display && (
              <> It was last updated on {resource.updated_display}.</>
            )
          }
        </p>
      </div>
    </div>
  </div>
)

Resource.propTypes = {
  resource: PropTypes.object.isRequired,
  all: PropTypes.bool
}

export default Resource
