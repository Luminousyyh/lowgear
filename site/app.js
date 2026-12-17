/* Lowgear homepage: an interactive, scripted rehearsal of the real loop. */
(function () {
  "use strict";

  var NOTE_TEXT = "Oat milk, coffee, and a quieter inbox.";
  var STEPS = [
    {
      id: "new",
      kicker: "Model proposes · step 1 of 4",
      title: "Click \u201cNew note\u201d",
      why: "\u201cOpen a fresh note.\u201d",
      json: '{"action":"click","x":232,"y":212}',
      cursor: [23.2, 32.6],
      log: "Approved. Clicked at (232, 212) \u2014 a new note is open.",
      button: "Approve & act"
    },
    {
      id: "type",
      kicker: "Model proposes · step 2 of 4",
      title: "Type a short note",
      why: "\u201cWrite the short note.\u201d",
      json: '{"action":"type","text":"Oat milk, coffee, \u2026"}',
      cursor: [46, 43],
      log: "Approved. Typed 38 characters into the note.",
      button: "Approve & act"
    },
    {
      id: "save",
      kicker: "Model proposes · step 3 of 4",
      title: "Click \u201cSave note\u201d",
      why: "\u201cSave the note.\u201d",
      json: '{"action":"click","x":1074,"y":688}',
      cursor: [87.0, 89.0],
      log: "Approved. Clicked at (1074, 688) \u2014 the note is saved.",
      button: "Approve & act"
    },
    {
      id: "finish",
      kicker: "Model proposes · step 4 of 4",
      title: "Finish the run",
      why: "\u201cThe note is saved.\u201d",
      json: '{"action":"finish","summary":"Created and saved a short note."}',
      cursor: null,
      log: "Approved. Finished: created and saved a short note.",
      button: "Approve & finish"
    }
  ];

  var START_LOG = "Step 0 of 4 executed. Read the proposal, then decide.";

  var state = {
    index: 0,
    executed: 0,
    done: false,
    declined: false,
    log: START_LOG
  };

  function $(id) {
    return document.getElementById(id);
  }

  var els = {
    stage: $("stage"),
    newBtn: $("mock-new"),
    saveBtn: $("mock-save"),
    empty: $("mock-empty"),
    note: $("mock-note"),
    noteText: $("note-text"),
    placeholder: $("note-placeholder"),
    caret: $("note-caret"),
    chip: $("note-chip"),
    chipLabel: $("note-chip-label"),
    foot: $("mock-foot"),
    cursor: document.querySelector(".mock-cursor"),
    toast: $("stage-toast"),
    pips: $("pips") ? Array.prototype.slice.call($("pips").children) : [],
    count: $("demo-count"),
    kicker: $("proposal-kicker"),
    title: $("proposal-title"),
    why: $("proposal-why"),
    json: $("proposal-json"),
    approve: $("approve-btn"),
    decline: $("decline-btn"),
    replay: $("replay-btn"),
    log: $("demo-log")
  };

  if (!els.stage || !els.approve) {
    return;
  }

  function setClass(node, name, on) {
    if (!node) return;
    if (on) node.classList.add(name);
    else node.classList.remove(name);
  }

  function render() {
    var completed = state.done && !state.declined;
    var declined = state.done && state.declined;
    var active = !state.done;
    var step = STEPS[Math.min(state.index, STEPS.length - 1)];
    var noteOpen = state.executed >= 1;
    var hasText = state.executed >= 2;
    var saved = state.executed >= 3;

    // Mock desktop state
    els.empty.hidden = noteOpen;
    els.note.hidden = !noteOpen;
    els.noteText.textContent = hasText ? NOTE_TEXT : "";
    els.placeholder.hidden = hasText;
    els.caret.hidden = !(hasText && !saved);
    setClass(els.chip, "saved", saved);
    els.chipLabel.textContent = saved ? "Saved" : "Draft";
    els.saveBtn.textContent = saved ? "Saved" : "Save note";
    setClass(els.saveBtn, "saved", saved);
    els.foot.textContent = saved
      ? "Saved locally in the simulated desktop"
      : "Lowgear demo \u00b7 simulated screen";
    els.toast.hidden = !saved;

    setClass(els.newBtn, "is-target", active && step.id === "new");
    setClass(els.saveBtn, "is-target", active && step.id === "save" && !saved);

    // Cursor position
    if (active && step.cursor) {
      setClass(els.cursor, "is-hidden", false);
      els.stage.style.setProperty("--cx", step.cursor[0] + "%");
      els.stage.style.setProperty("--cy", step.cursor[1] + "%");
    } else {
      setClass(els.cursor, "is-hidden", true);
    }

    // Progress pips
    els.pips.forEach(function (pip, i) {
      setClass(pip, "done", i < state.executed);
      setClass(pip, "current", active && i === state.index);
    });

    if (completed) {
      els.count.textContent = "Run complete";
      els.kicker.textContent = "Goal reached";
      els.title.textContent = "Saved in the simulated desktop";
      els.why.textContent = "\u201cCreated and saved a short note.\u201d";
      els.json.textContent = '{"action":"finish","summary":"Created and saved a short note."}';
    } else if (declined) {
      els.count.textContent = "Stopped after " + state.executed + " of 4";
      els.kicker.textContent = "Declined";
      els.title.textContent = "Nothing further was sent.";
      els.why.textContent = "You stopped at step " + (state.index + 1) + ". The desktop stays as it is.";
      els.json.textContent = step.json;
    } else {
      els.count.textContent = "Proposal " + (state.index + 1) + " of 4";
      els.kicker.textContent = step.kicker;
      els.title.textContent = step.title;
      els.why.textContent = step.why;
      els.json.textContent = step.json;
    }

    els.approve.hidden = !active;
    els.decline.hidden = !active;
    els.replay.hidden = active;
    if (active) {
      els.approve.textContent = step.button + " \u2192";
    }

    els.log.textContent = state.log;
    setClass(els.log, "is-done", completed);
    setClass(els.log, "is-declined", declined);
  }

  els.approve.addEventListener("click", function () {
    if (state.done) return;
    var step = STEPS[state.index];
    state.executed = Math.min(STEPS.length, state.executed + 1);
    state.log = step.log;
    if (step.id === "finish") {
      state.done = true;
      state.declined = false;
    } else {
      state.index = Math.min(STEPS.length - 1, state.index + 1);
    }
    render();
  });

  els.decline.addEventListener("click", function () {
    if (state.done) return;
    state.done = true;
    state.declined = true;
    state.log = "Declined. No further action was executed.";
    render();
  });

  els.replay.addEventListener("click", function () {
    state.index = 0;
    state.executed = 0;
    state.done = false;
    state.declined = false;
    state.log = START_LOG;
    render();
  });

  render();

  // Copy buttons with a fallback for browsers without the async clipboard API.
  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text);
    }
    return new Promise(function (resolve, reject) {
      var area = document.createElement("textarea");
      area.value = text;
      area.setAttribute("readonly", "");
      area.style.position = "fixed";
      area.style.opacity = "0";
      document.body.appendChild(area);
      area.select();
      try {
        var ok = document.execCommand("copy");
        document.body.removeChild(area);
        if (ok) resolve();
        else reject(new Error("copy failed"));
      } catch (err) {
        document.body.removeChild(area);
        reject(err);
      }
    });
  }

  Array.prototype.forEach.call(document.querySelectorAll(".copy"), function (btn) {
    var original = btn.textContent;
    var timer = null;
    btn.addEventListener("click", function () {
      var text = btn.getAttribute("data-copy") || "";
      copyText(text).then(
        function () {
          btn.textContent = "Copied";
          btn.classList.add("copied");
          window.clearTimeout(timer);
          timer = window.setTimeout(function () {
            btn.textContent = original;
            btn.classList.remove("copied");
          }, 1600);
        },
        function () {
          btn.textContent = "Select & copy";
          window.clearTimeout(timer);
          timer = window.setTimeout(function () {
            btn.textContent = original;
          }, 1600);
        }
      );
    });
  });

  var year = $("year");
  if (year) {
    year.textContent = String(new Date().getFullYear());
  }
})();
