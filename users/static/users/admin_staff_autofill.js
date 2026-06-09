(() => {
  function setField(input, value) {
    if (!input) return;
    const current = input.value || "";
    const previous = input.dataset.autofill || "";
    const next = value || "";
    if (!current || current === previous) {
      input.value = next;
      input.dataset.autofill = next;
    }
  }

  function fillFromStaff(staffId) {
    if (!staffId) return;
    fetch(`/api/staff/${staffId}/`, { credentials: "same-origin" })
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (!data) return;
        setField(document.getElementById("id_first_name"), data.first_name);
        setField(document.getElementById("id_last_name"), data.last_name);
        setField(document.getElementById("id_email"), data.institutional_email);
      })
      .catch(() => {});
  }

  document.addEventListener("DOMContentLoaded", () => {
    const staffSelect = document.getElementById("id_staff");
    if (!staffSelect) return;
    staffSelect.addEventListener("change", (event) => fillFromStaff(event.target.value));
    if (staffSelect.value) {
      fillFromStaff(staffSelect.value);
    }
  });
})();
