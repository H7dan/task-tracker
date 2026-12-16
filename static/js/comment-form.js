// Stops an empty comment (or one of only spaces) without files before it is sent, so the
// user stays on the task page. Too many files are stopped by file-limit.js, loaded first.
// The server checks both again.
document.querySelectorAll("form.comment-form").forEach(function (form) {
  const body = form.elements.body;
  const files = form.elements.files;
  const emptyError = form.querySelector("[data-empty-error]");

  form.addEventListener("submit", function (event) {
    // file-limit.js has already stopped the form: one note at a time.
    if (event.defaultPrevented) {
      return;
    }
    if (body.value.trim() === "" && files.files.length === 0) {
      event.preventDefault();
      emptyError.hidden = false;
      body.focus();
    }
  });
  body.addEventListener("input", function () {
    emptyError.hidden = true;
  });
  files.addEventListener("change", function () {
    emptyError.hidden = true;
  });
});
