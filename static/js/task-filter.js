// Last task list filter of each project, in localStorage "taskFilter:<project id>".
// A list URL without ?filter= opens the remembered tab; any URL with it saves the tab.
// The server never reads this value: it is only a shortcut to a URL the user could type.
(function () {
  const key = "taskFilter:" + document.currentScript.dataset.project;
  const params = new URLSearchParams(location.search);

  try {
    if (params.has("filter")) {
      localStorage.setItem(key, params.get("filter"));
      return;
    }
    const saved = localStorage.getItem(key);
    // "my" is the server default, so it needs no second page load.
    if (saved && saved !== "my") {
      params.set("filter", saved);
      // replace(), not assign(): the unfiltered URL stays out of the Back button history.
      location.replace("?" + params);
    }
  } catch {
    // Storage can be blocked, for example in some private modes; the list still works.
  }
})();
