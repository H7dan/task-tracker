// The error dialog of base.html is rendered open, so without JavaScript its messages stay on
// the page as text. Here it reopens as a modal over the page; OK closes it (method="dialog").
const errorDialog = document.getElementById("error-dialog");
if (errorDialog) {
  errorDialog.close();
  errorDialog.showModal();
}
