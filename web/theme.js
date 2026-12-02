// Theme switching for the web player.
//
// index.html links one generated stylesheet per theme (web/themes/*.css, built from
// web/tokens.json). Each defines the same --cm-* variables on :root, so exactly one may
// apply at a time. The inactive ones keep media="not all": browsers still download a
// stylesheet whose media does not match, so a later switch shows no unstyled flash.
// (A `disabled` link is not fetched until it is enabled, which is why media is used.)

export var THEMES = ['terminal', 'reader', 'crt'];
export var PHOSPHORS = ['amber', 'green', 'white'];

// Make `theme` the live stylesheet. `phosphor` only matters for crt; omitted, the last
// phosphor set stays (or the stylesheet's own default when none was ever set).
export function applyTheme(theme, phosphor) {
  if (THEMES.indexOf(theme) === -1) theme = 'terminal';
  var root = document.documentElement;
  if (phosphor && PHOSPHORS.indexOf(phosphor) !== -1) root.dataset.phosphor = phosphor;
  if (root.dataset.theme === theme) return;
  var links = document.querySelectorAll('link[data-theme-sheet]');
  for (var i = 0; i < links.length; i++) {
    links[i].media = links[i].dataset.themeSheet === theme ? 'all' : 'not all';
  }
  root.dataset.theme = theme;
}
