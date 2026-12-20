// Drop zone, on the home page and on the analyzer's upload page.
//
// Without this script the form still works: choose a file, press Analyze, and the server
// answers with a redirect. With it, the file can be dragged in, is sent as soon as it is
// picked and, when the browser can, is compressed with gzip first: a CSV shrinks 5 to 10
// times, so it arrives in a fraction of the time. The server reads .gz files as they are.
(function () {
  "use strict";
  var MB = 1024 * 1024;
  var MAX_SENT = 30 * MB;      // what the server accepts (compressed or not)
  var MAX_ORIGINAL = 50 * MB;  // what the analyzer reads once decompressed
  var ALLOWED = /\.(csv|tsv|txt|gz|xlsx|xls|ods)$/i;
  var SPREADSHEET = /\.(xlsx|xls|ods)$/i;  // already compressed inside: sent as they are
  var form = document.getElementById("drop");
  // The page's language comes with the form (data-msg-*); English if a page has none.
  var data = (form && form.dataset) || {};
  var MESSAGES = {
    size: data.msgSize || "That file is too large: up to 30 MB can be sent (50 MB once decompressed). Compress it with gzip (.csv.gz) and try again.",
    type: data.msgType || "Only .csv, .xlsx, .xls, .ods, .tsv, .txt and .csv.gz files can be analyzed.",
    empty: data.msgEmpty || "That file is empty.",
    missing: data.msgMissing || "No file arrived. Choose a file and try again.",
    network: data.msgNetwork || "The file couldn't be sent. Check your connection and try again."
  };
  var OPENING = data.opening || "Opening {name}…";
  var input = document.getElementById("file");
  var title = document.getElementById("drop-title");
  var error = document.getElementById("drop-error");
  if (!form || !input) return;
  var idleTitle = title.textContent;

  function showError(text) {
    error.textContent = text;
    error.hidden = false;
    form.classList.remove("busy");
    title.textContent = idleTitle;
  }

  function compress(file) {
    if (!window.CompressionStream || /\.gz$/i.test(file.name) || SPREADSHEET.test(file.name)) return Promise.resolve(file);
    var stream = file.stream().pipeThrough(new CompressionStream("gzip"));
    return new Response(stream).blob();
  }

  function send(file) {
    if (!file) return;
    if (!ALLOWED.test(file.name)) return showError(MESSAGES.type);
    if (file.size === 0) return showError(MESSAGES.empty);
    if (file.size > (window.CompressionStream ? MAX_ORIGINAL : MAX_SENT)) return showError(MESSAGES.size);
    if (!window.fetch || !window.Promise) { form.submit(); return; }

    error.hidden = true;
    form.classList.add("busy");
    title.textContent = OPENING.replace("{name}", file.name);

    compress(file).then(function (body) {
      if (body.size > MAX_SENT) throw { code: "size" };
      var data = new FormData();
      data.append("file", body, file.name);  // keeps the original name; the server sees the gzip itself
      return fetch(form.action, { method: "POST", body: data, headers: { "X-Upload": "fetch" } });
    }).then(function (response) {
      return response.json().catch(function () { return {}; }).then(function (answer) {
        if (answer.location) { window.location.assign(answer.location); return; }
        if (answer.message) throw { text: answer.message };  // the analyzer's own words
        throw { code: answer.error || (response.status === 413 ? "size" : "missing") };
      });
    }).catch(function (problem) {
      var text = problem && (problem.text || MESSAGES[problem.code]);
      showError(text || MESSAGES.network);
    });
  }

  input.addEventListener("change", function () { send(input.files[0]); });

  ["dragenter", "dragover"].forEach(function (name) {
    form.addEventListener(name, function (e) { e.preventDefault(); form.classList.add("over"); });
  });
  ["dragleave", "drop"].forEach(function (name) {
    form.addEventListener(name, function (e) { e.preventDefault(); form.classList.remove("over"); });
  });
  form.addEventListener("drop", function (e) {
    var files = e.dataTransfer && e.dataTransfer.files;
    if (files && files.length) send(files[0]);
  });

  window.addEventListener("pageshow", function () {
    form.classList.remove("busy");
    title.textContent = idleTitle;
  });
})();
