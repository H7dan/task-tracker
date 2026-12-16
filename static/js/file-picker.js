// File inputs hidden behind a paperclip (comments/_paperclip.html): lists the chosen files
// in the form's [data-file-list] with a × each, and adds a new choice in the picker to the
// files chosen before, as in a chat. Load it after file-limit.js, which counts the files.
document.querySelectorAll("[data-file-list]").forEach(function (fileList) {
  const files = fileList.closest("form").elements.files;
  let chosen = Array.from(files.files);

  // A FileList cannot be changed, so a DataTransfer builds a new one for the input.
  function setFiles(list) {
    const transfer = new DataTransfer();
    list.forEach(function (file) {
      transfer.items.add(file);
    });
    files.files = transfer.files;
  }

  function showChosen() {
    fileList.replaceChildren();
    chosen.forEach(function (file, index) {
      const item = document.createElement("li");
      // textContent, not innerHTML: a file name is shown as text, never run as markup.
      item.textContent = file.name;
      const remove = document.createElement("button");
      remove.type = "button";
      remove.textContent = "×";
      remove.setAttribute("aria-label", "Remove " + file.name);
      remove.addEventListener("click", function () {
        chosen.splice(index, 1);
        setFiles(chosen);
        // Lets file-limit.js count the files again and redraws this list.
        files.dispatchEvent(new Event("change"));
        files.focus();
      });
      item.append(remove);
      fileList.append(item);
    });
    fileList.hidden = chosen.length === 0;
  }

  // The browser fires "input" before "change", so the merged list is ready when
  // file-limit.js counts the files on "change".
  files.addEventListener("input", function () {
    setFiles(chosen.concat(Array.from(files.files)));
  });
  files.addEventListener("change", function () {
    chosen = Array.from(files.files);
    showChosen();
  });
  showChosen();
});
