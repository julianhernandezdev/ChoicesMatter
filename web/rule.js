// Terminal-DOM rule lines (`──── Label ────`). Pure string helpers, no DOM, so Node tests can import them.
//
// The dashes stay real U+2500 glyphs (CRT glow and font rendering are unchanged), but ruleHtml splits
// a labelled rule into three spans so CSS can shrink it to its column on narrow screens:
//   .rule-dash-l   left dashes, clipped from the left (they keep their end next to the label)
//   .rule-label    the label, white-space: pre, never shrinks below the column
//   .rule-dash-r   right dashes, clipped from the right
// Both dash spans shrink in proportion to their length, so the label stays centred at every width.
// When the rule fits, the spans lay out back to back and the line is identical to makeRule's string.

// Assumption: width is a character count; the label is padded with one space on each side.
export function makeRule(text, width) {
  if (!text) return '─'.repeat(width);
  var inner = ' ' + text + ' ';
  if (inner.length >= width) return inner;
  var dashes = width - inner.length;
  var left = Math.floor(dashes / 2);
  return '─'.repeat(left) + inner + '─'.repeat(dashes - left);
}

function esc(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

// Inner HTML for a rule element (.terminal-rule, .terminal-panel-title, .terminal-separator,
// .terminal-ending-label). Text content always equals makeRule(text, width).
export function ruleHtml(text, width) {
  if (!text) return '<span class="rule-dash rule-dash-r">' + makeRule('', width) + '</span>';
  var inner = ' ' + text + ' ';
  if (inner.length >= width) return '<span class="rule-label">' + esc(inner) + '</span>';
  var dashes = width - inner.length;
  var left = Math.floor(dashes / 2);
  return '<span class="rule-dash rule-dash-l">' + '─'.repeat(left) + '</span>' +
    '<span class="rule-label">' + esc(inner) + '</span>' +
    '<span class="rule-dash rule-dash-r">' + '─'.repeat(dashes - left) + '</span>';
}
