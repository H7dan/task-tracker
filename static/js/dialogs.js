// Behavior shared by every <dialog> of the site; base.html loads it on every page.
// - A button with data-dialog="<id>" opens <dialog id="<id>"> as a modal. A button inside with
//   data-countdown="5" stays disabled for 5 seconds (countdown.js).
// - A dialog closes with Escape (built into <dialog>), a button with data-close, or a click on
//   the backdrop.
// - The error dialog of base.html is reopened as a modal.
// One listener on the document serves every button, also those added to the page later.
document.addEventListener("click", function (event) {
  const opener = event.target.closest("[data-dialog]");
  if (opener) {
    const dialog = document.getElementById(opener.dataset.dialog);
    dialog.querySelectorAll("[data-countdown]").forEach(function (button) {
      startCountdown(button, Number(button.dataset.countdown));
    });
    dialog.showModal();
    return;
  }
  // The content fills the dialog box (.dialog-body), so only a click on the backdrop reports
  // the dialog element itself.
  const dialog = event.target.closest("dialog");
  if (dialog && (event.target === dialog || event.target.closest("[data-close]"))) {
    dialog.close();
  }
});

// The error dialog is rendered open, so without JavaScript its messages stay on the page as
// text. Here it reopens as a modal over the page; OK closes it (method="dialog").
const errorDialog = document.getElementById("error-dialog");
if (errorDialog) {
  errorDialog.close();
  errorDialog.showModal();
}
