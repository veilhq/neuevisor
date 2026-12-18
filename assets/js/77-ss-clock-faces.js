/* Screensaver clock faces. Each registers into window.ssClockFaces with mount, update(el, now), unmount and
   meta.name; structural faces build their parts in mount and clear them in unmount so a switch leaves no orphans. */
(function () {
  "use strict";

  var faces = window.ssClockFaces;
  if (!faces) return;

  function pad2(n) { return String(n).padStart(2, "0"); }

  // Single-box faces compose the shared filled chip.
  var CHIP_CLASSES = ["status-chip", "status-chip-filled"];
  function addChip(el) { CHIP_CLASSES.forEach(function (c) { el.classList.add(c); }); }
  function removeChip(el) { CHIP_CLASSES.forEach(function (c) { el.classList.remove(c); }); }

  faces["digital-24"] = {
    mount: function (el) { addChip(el); el.classList.add("clock-face-digital"); },
    unmount: function (el) { removeChip(el); el.classList.remove("clock-face-digital"); el.textContent = ""; },
    update: function (el, now) {
      el.textContent = pad2(now.getHours()) + ":" + pad2(now.getMinutes()) + ":" + pad2(now.getSeconds());
    },
    meta: { name: "Digital 24h" }
  };

  faces["digital-12"] = {
    mount: function (el) { addChip(el); el.classList.add("clock-face-digital"); },
    unmount: function (el) { removeChip(el); el.classList.remove("clock-face-digital"); el.textContent = ""; },
    update: function (el, now) {
      var h = now.getHours(), h12 = h % 12 || 12;
      el.textContent = pad2(h12) + ":" + pad2(now.getMinutes()) + ":" + pad2(now.getSeconds()) + " " + (h < 12 ? "AM" : "PM");
    },
    meta: { name: "Digital 12h" }
  };

  var HOUR_WORDS = ["TWELVE", "ONE", "TWO", "THREE", "FOUR", "FIVE", "SIX", "SEVEN", "EIGHT", "NINE", "TEN", "ELEVEN", "TWELVE"];
  var MINUTE_WORDS = [
    "", "ONE", "TWO", "THREE", "FOUR", "FIVE", "SIX", "SEVEN", "EIGHT", "NINE",
    "TEN", "ELEVEN", "TWELVE", "THIRTEEN", "FOURTEEN", "FIFTEEN", "SIXTEEN",
    "SEVENTEEN", "EIGHTEEN", "NINETEEN", "TWENTY", "TWENTY-ONE", "TWENTY-TWO",
    "TWENTY-THREE", "TWENTY-FOUR", "TWENTY-FIVE", "TWENTY-SIX", "TWENTY-SEVEN",
    "TWENTY-EIGHT", "TWENTY-NINE"
  ];

  // The exact minute in words; past the half hour it counts down to the next hour.
  function wordClockText(now) {
    var h = now.getHours(), m = now.getMinutes(), hour = HOUR_WORDS[h % 12], next = HOUR_WORDS[(h + 1) % 12];
    if (m === 0) return "IT IS " + hour;
    if (m === 15) return "IT IS QUARTER PAST " + hour;
    if (m === 30) return "IT IS HALF PAST " + hour;
    if (m === 45) return "IT IS QUARTER TO " + next;
    if (m < 30) return "IT IS " + MINUTE_WORDS[m] + (m === 1 ? " MINUTE" : " MINUTES") + " PAST " + hour;
    var rem = 60 - m;
    return "IT IS " + MINUTE_WORDS[rem] + (rem === 1 ? " MINUTE" : " MINUTES") + " TO " + next;
  }

  faces["word-clock"] = {
    mount: function (el) { addChip(el); el.classList.add("clock-face-word"); },
    unmount: function (el) { removeChip(el); el.classList.remove("clock-face-word"); el.textContent = ""; },
    update: function (el, now) { el.textContent = wordClockText(now); },
    meta: { name: "Word Clock" }
  };

  // HvViz sets className on its target, so the LCD and flip faces render into an inner child.
  faces["lcd"] = {
    mount: function (el) { el.classList.add("clock-face-lcd"); el.innerHTML = '<span data-face="lcd"></span>'; },
    unmount: function (el) { el.classList.remove("clock-face-lcd"); el.innerHTML = ""; },
    update: function (el, now) {
      var host = window.HvViz && el.querySelector('[data-face="lcd"]');
      if (host) HvViz.segmentDisplay(host, { value: pad2(now.getHours()) + ":" + pad2(now.getMinutes()) + ":" + pad2(now.getSeconds()) });
    },
    meta: { name: "LCD" }
  };

  faces["flip"] = {
    mount: function (el) { el.classList.add("clock-face-flip"); el.innerHTML = '<span data-face="flip"></span>'; },
    unmount: function (el) { el.classList.remove("clock-face-flip"); el.innerHTML = ""; },
    update: function (el, now) {
      var host = window.HvViz && el.querySelector('[data-face="flip"]');
      if (host) HvViz.flip(host, { value: pad2(now.getHours()) + ":" + pad2(now.getMinutes()) });
    },
    meta: { name: "Flip" }
  };

  // Each digit is a 3 by 5 grid of viz cells; lit cells take the accent.
  var DOT_GLYPHS = {
    "0": [[1,1,1],[1,0,1],[1,0,1],[1,0,1],[1,1,1]],
    "1": [[0,1,0],[1,1,0],[0,1,0],[0,1,0],[1,1,1]],
    "2": [[1,1,1],[0,0,1],[1,1,1],[1,0,0],[1,1,1]],
    "3": [[1,1,1],[0,0,1],[1,1,1],[0,0,1],[1,1,1]],
    "4": [[1,0,1],[1,0,1],[1,1,1],[0,0,1],[0,0,1]],
    "5": [[1,1,1],[1,0,0],[1,1,1],[0,0,1],[1,1,1]],
    "6": [[1,1,1],[1,0,0],[1,1,1],[1,0,1],[1,1,1]],
    "7": [[1,1,1],[0,0,1],[0,1,0],[0,1,0],[0,1,0]],
    "8": [[1,1,1],[1,0,1],[1,1,1],[1,0,1],[1,1,1]],
    "9": [[1,1,1],[1,0,1],[1,1,1],[0,0,1],[1,1,1]]
  };
  faces["dot-matrix"] = {
    mount: function (el) { el.classList.add("clock-face-dots"); },
    unmount: function (el) { el.classList.remove("clock-face-dots"); el.innerHTML = ""; },
    update: function (el, now) {
      var str = pad2(now.getHours()) + ":" + pad2(now.getMinutes()), html = "";
      for (var i = 0; i < str.length; i++) {
        var g = DOT_GLYPHS[str.charAt(i)];
        if (!g) { html += '<span class="dots-colon"></span>'; continue; }
        html += '<span class="dots-digit">';
        for (var r = 0; r < 5; r++) {
          for (var c = 0; c < 3; c++) html += '<span class="viz-cell' + (g[r][c] ? ' viz-cell-filled dots-on' : '') + '"></span>';
        }
        html += '</span>';
      }
      el.innerHTML = html;
      var accent = window.ssGetAccent ? window.ssGetAccent() : "#e0e0e0", lit = el.querySelectorAll(".dots-on");
      for (var k = 0; k < lit.length; k++) lit[k].style.background = accent;
    },
    meta: { name: "Dot Matrix" }
  };
})();
