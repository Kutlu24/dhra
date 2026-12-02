/* Puts the passages collected by selection into the claim form. */
(function () {
  var basket = JSON.parse(sessionStorage.getItem('dhra-cite') || '{}');
  Object.keys(basket).forEach(function (role) {
    var field = document.querySelector('textarea[name="' + role + '"]');
    if (!field) return;
    var lines = field.value.split('\n').map(function (l) { return l.trim(); }).filter(Boolean);
    basket[role].forEach(function (line) { if (lines.indexOf(line) === -1) lines.push(line); });
    field.value = lines.join('\n');
  });
  var form = document.querySelector('form[action="/claims/assess"]');
  form.addEventListener('submit', function () { sessionStorage.removeItem('dhra-cite'); });
  var clear = document.getElementById('cite-clear');
  clear.addEventListener('click', function () {
    sessionStorage.removeItem('dhra-cite');
    form.querySelectorAll('textarea').forEach(function (t) { t.value = ''; });
  });
})();
