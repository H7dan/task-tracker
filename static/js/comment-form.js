// Stops an empty comment (or one of only spaces) before it is sent and shows a short note
// above the field, so the user stays on the task page. The server checks it again.
document.querySelectorAll("form.comment-form").forEach(function (form) {
  const body = form.elements.body;
  const error = form.querySelector("[data-empty-error]");
  form.addEventListener("submit", function (event) {
    if (body.value.trim() === "") {
      event.preventDefault();
      error.hidden = false;
      body.focus();
    }
  });
  body.addEventListener("input", function () {
    error.hidden = true;
  });
});
