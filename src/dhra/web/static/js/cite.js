/* Select text in a transcription and keep it as evidence for the next claim.
   Offsets are counted in code points, as the server counts them. */
(function () {
  var box = document.getElementById('cite-text');
  var text = JSON.parse(document.getElementById('cite-data').textContent);
  var points = Array.from(text);
  var start = Number(box.dataset.start), end = Number(box.dataset.end);
  // one text node per part; textContent keeps every character, \r included
  function part(from, to, tag) {
    var node = document.createElement(tag);
    node.textContent = points.slice(from, to).join('');
    box.appendChild(node);
  }
  if (start > 0 || end < points.length) { part(0, start, 'span'); part(start, end, 'mark'); part(end, points.length, 'span'); }
  else { part(0, points.length, 'span'); }

  var buttons = Array.from(document.querySelectorAll('.cite-actions button'));
  var selected = null;
  function offset(node, at) {
    var range = document.createRange();
    range.setStart(box, 0);
    range.setEnd(node, at);
    return Array.from(range.cloneContents().textContent).length;
  }
  document.addEventListener('selectionchange', function () {
    var selection = window.getSelection();
    if (!selection.rangeCount) return;
    var range = selection.getRangeAt(0);
    if (selection.isCollapsed || !box.contains(range.startContainer) || !box.contains(range.endContainer)) return;
    selected = [offset(range.startContainer, range.startOffset), offset(range.endContainer, range.endOffset)];
    buttons.forEach(function (b) { b.disabled = selected[1] <= selected[0]; });
  });
  buttons.forEach(function (button) {
    button.addEventListener('click', function () {
      if (!selected) return;
      var line = [box.dataset.item, box.dataset.rep, selected[0], selected[1]].join(',');
      var basket = JSON.parse(sessionStorage.getItem('dhra-cite') || '{}');
      var list = basket[button.dataset.role] || [];
      if (list.indexOf(line) === -1) list.push(line);
      basket[button.dataset.role] = list;
      sessionStorage.setItem('dhra-cite', JSON.stringify(basket));
      var status = document.getElementById('cite-status');
      status.textContent = status.dataset.added + ' \u201c' + points.slice(selected[0], selected[1]).join('').slice(0, 120) + '\u201d';
    });
  });
})();
