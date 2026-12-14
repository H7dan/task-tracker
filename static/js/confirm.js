// Asks before submitting any form with data-confirm="question", for actions that are
// annoying to undo by accident. One listener on the document covers every such form.
document.addEventListener("submit", function (event) {
  const question = event.target.dataset.confirm;
  if (question && !confirm(question)) {
    event.preventDefault();
  }
});
