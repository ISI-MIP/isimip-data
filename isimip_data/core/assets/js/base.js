import '../scss/base.scss'

const RESET_DELAY = 1500

const timers = new WeakMap()

const showCopied = (button) => {
  const symbol = button.querySelector('.material-symbols-rounded')
  if (!symbol) {
    return
  }
  if (!button.classList.contains('copied')) {
    // remember how the button looked like to restore it afterwards
    symbol.dataset.original = symbol.textContent
    button.dataset.originalTitle = button.title
  }
  symbol.textContent = 'check'
  button.title = 'Copied'
  button.classList.add('copied', 'text-success')
  clearTimeout(timers.get(button))
  timers.set(button, setTimeout(() => {
    symbol.textContent = symbol.dataset.original
    button.title = button.dataset.originalTitle
    button.classList.remove('copied', 'text-success')
  }, RESET_DELAY))
}

// delegated, so also works for buttons which are rendered later by react
document.addEventListener('click', (event) => {
  const button = event.target.closest('.copy-to-clipboard')
  if (!button) {
    return
  }
  const code = button.querySelector('code')
  if (!code) {
    return
  }
  navigator.clipboard.writeText(code.textContent).then(() => {
    showCopied(button)
  }, () => {
    // if the clipboard is not available or the write was rejected we stay quiet
  })
})
