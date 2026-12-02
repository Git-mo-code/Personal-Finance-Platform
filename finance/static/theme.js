// Background colour switcher for the sign-in and create-account pages.
// Loaded as a separate file because the Content-Security-Policy blocks inline scripts.
// The last theme shown is remembered in this browser only (localStorage); nothing is sent to the server.
//
// Behaviour:
//  - Every time the page opens or reloads, it shows the NEXT theme after the last one shown.
//    (The very first visit starts with the first theme.)
//  - The round button switches to the next theme immediately; the following page load
//    continues from there.
(function () {
  var themes = ['cream-orange', 'orange-cream', 'cream-olive', 'olive-cream', 'blue-burgundy', 'burgundy-blue'];
  var names = {
    'cream-orange': 'cream with orange', 'orange-cream': 'orange with cream',
    'cream-olive': 'cream with olive', 'olive-cream': 'olive with cream',
    'blue-burgundy': 'light blue with burgundy', 'burgundy-blue': 'burgundy with light blue'
  };
  var button = document.getElementById('theme-button');
  if (!button) return;

  function saved() {
    try { return localStorage.getItem('authTheme'); } catch (error) { return null; }
  }

  function remember(theme) {
    try { localStorage.setItem('authTheme', theme); } catch (error) { /* private mode: still works for this page */ }
  }

  function after(theme) {
    return themes[(themes.indexOf(theme) + 1) % themes.length];
  }

  function apply(theme) {
    if (themes.indexOf(theme) < 0) theme = themes[0];
    document.body.setAttribute('data-theme', theme);
    var next = after(theme);
    button.setAttribute('data-next', next);
    button.setAttribute('aria-label', 'Change background colours. Next: ' + names[next]);
    button.title = 'Next colours: ' + names[next];
    return theme;
  }

  // On every page load: move on to the theme after the last one shown (first visit: first theme).
  var last = saved();
  var current = apply(themes.indexOf(last) < 0 ? themes[0] : after(last));
  remember(current);
  button.hidden = false;

  // Manual switch: jump to the next theme now.
  button.addEventListener('click', function () {
    current = apply(after(current));
    remember(current);
  });
})();
