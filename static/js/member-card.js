// Profile card: a click on a member name (a link with data-member-card) loads the card page
// and shows its .member-card block in <dialog id="member-card-dialog"> from base.html.
// Without JavaScript, or when loading fails, the link simply opens the card page.
document.addEventListener("click", async function (event) {
  const link = event.target.closest("a[data-member-card]");
  // Ctrl, Cmd, or Shift click keeps its usual meaning: open the page in a new tab or window.
  if (!link || event.ctrlKey || event.metaKey || event.shiftKey) {
    return;
  }
  event.preventDefault();
  const dialog = document.getElementById("member-card-dialog");
  try {
    const response = await fetch(link.href);
    if (!response.ok) {
      throw new Error(response.status);
    }
    const page = new DOMParser().parseFromString(await response.text(), "text/html");
    dialog.querySelector("[data-card]").replaceChildren(page.querySelector(".member-card"));
    dialog.showModal(); // Close and the backdrop close it (dialogs.js)
  } catch {
    location.href = link.href;
  }
});
