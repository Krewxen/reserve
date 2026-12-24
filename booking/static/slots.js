document.querySelectorAll(".slot").forEach(button => {
  button.addEventListener("click", () => {
    document.getElementById("id_start").value = button.dataset.start;
    document.getElementById("id_end").value = button.dataset.end;
    document.getElementById("id_start").focus();
  });
});
