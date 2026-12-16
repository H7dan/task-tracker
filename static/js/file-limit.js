// Stops a form whose file input with data-max-files has more files chosen than allowed, so
// the user stays on the page. The browser cannot limit the system file picker itself, so the
// note shows right after the choice and the form is not sent until it is fixed. The server
// checks the limit again.
document.querySelectorAll("form input[data-max-files]").forEach(function (files) {
  const form = files.form;
  const error = form.querySelector("[data-files-error]");
  const maxFiles = Number(files.dataset.maxFiles);

  form.addEventListener("submit", function (event) {
    if (files.files.length > maxFiles) {
      event.preventDefault();
      error.hidden = false;
      files.focus();
    }
  });
  files.addEventListener("change", function () {
    error.hidden = files.files.length <= maxFiles;
  });
});
