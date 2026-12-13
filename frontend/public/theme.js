// The theme before the first paint: the user's choice in this browser, otherwise the system setting.
// A file, not an inline script, so the Content-Security-Policy can forbid inline scripts altogether.
;(function () {
  var mode
  try {
    mode = localStorage.getItem('lv.theme')
  } catch {
    // storage can be blocked; the system setting decides then
  }
  if (mode !== 'light' && mode !== 'dark') mode = matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark'
  document.documentElement.setAttribute('data-ix-color-schema', mode)
})()
