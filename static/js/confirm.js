// Asks before submitting any form with data-confirm="question", for actions that are hard to
// undo. One listener on the document covers every such form. The question opens in our own
// <dialog id="confirm-dialog"> from base.html, not in window.confirm(): embedded and automated
// browsers may suppress the built-in prompt or accept it without showing it.
// data-confirm-delay="5" keeps OK disabled for 5 seconds (countdown.js).
document.addEventListener("submit", function (event) {
  const form = event.target;
  const question = form.dataset.confirm;
  if (!question) {
    return;
  }
  event.preventDefault();
  const dialog = document.getElementById("confirm-dialog");
  dialog.querySelector("[data-question]").textContent = question;
  const ok = dialog.querySelector("[data-ok]");
  // The dialog is shared: a delay of 0 also undoes the countdown of an earlier question.
  startCountdown(ok, Number(form.dataset.confirmDelay || 0));
  ok.onclick = function () {
    dialog.close();
    // submit() does not fire the submit event again, so the dialog does not reopen.
    form.submit();
  };
  dialog.showModal();
});

document.addEventListener("click", function (event) {
  const dialog = document.getElementById("confirm-dialog");
  // Cancel, or a click on the backdrop: the content fills the dialog, so only the backdrop
  // reports the dialog element itself. Escape closes it by itself.
  if (event.target === dialog || event.target.closest("#confirm-dialog [data-close]")) {
    dialog.close();
  }
});
