// Stops a comment that the server would reject before it is sent, so the user stays on the
// task page: an empty one (or one of only spaces) without files, or one with too many files.
// The server checks both again.
document.querySelectorAll("form.comment-form").forEach(function (form) {
  const body = form.elements.body;
  const files = form.elements.files;
  const emptyError = form.querySelector("[data-empty-error]");
  const filesError = form.querySelector("[data-files-error]");
  const maxFiles = Number(files.dataset.maxFiles);

  form.addEventListener("submit", function (event) {
    if (files.files.length > maxFiles) {
      event.preventDefault();
      filesError.hidden = false;
      files.focus();
    } else if (body.value.trim() === "" && files.files.length === 0) {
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
    // Shown at once, so the user can pick the files again before sending.
    filesError.hidden = files.files.length <= maxFiles;
  });
});
