// Modal forms: a button with data-dialog="<id>" opens <dialog id="<id>">. The dialog closes
// with Escape (built into <dialog>), its Cancel button, or a click outside its content.
// Loaded at the end of <body>, so the buttons already exist.
document.querySelectorAll("[data-dialog]").forEach(function (button) {
  const dialog = document.getElementById(button.dataset.dialog);
  button.addEventListener("click", function () {
    dialog.showModal();
  });
});

document.querySelectorAll("dialog").forEach(function (dialog) {
  dialog.addEventListener("click", function (event) {
    // The content fills the dialog box, so only the backdrop reports the dialog itself.
    if (event.target === dialog || event.target.hasAttribute("data-close")) {
      dialog.close();
    }
  });
});
