// Unsent status transition comments in sessionStorage "transitionComment:<task id>:<to status>".
// A form with data-comment-key saves its comment while the user types, puts it back after a
// reload, and forgets it on submit, when the comment goes to the server and into the history.
// One key per transition, so a draft for Rework never replaces the default text of Production.
document.querySelectorAll("form[data-comment-key]").forEach(function (form) {
  const key = form.dataset.commentKey;
  const comment = form.elements.comment;
  try {
    const saved = sessionStorage.getItem(key);
    if (saved !== null) {
      comment.value = saved;
    }
    comment.addEventListener("input", function () {
      sessionStorage.setItem(key, comment.value);
    });
    form.addEventListener("submit", function () {
      sessionStorage.removeItem(key);
    });
  } catch {
    // Storage can be blocked, for example in some private modes; the form still works.
  }
});
