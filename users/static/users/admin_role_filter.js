(() => {
  function extractLabelMap(select) {
    const map = new Map()
    Array.from(select.options).forEach((option) => {
      map.set(option.value, option.textContent)
    })
    return map
  }

  function setRoles(select, roles, previousValue, labelMap) {
    select.innerHTML = ""
    roles.forEach((role) => {
      const option = document.createElement("option")
      option.value = role.code
      option.textContent = role.label
      select.appendChild(option)
    })
    if (previousValue && roles.some((role) => role.code === previousValue)) {
      select.value = previousValue
    }
    select.disabled = roles.length === 0
    if (roles.length === 0 && previousValue && labelMap.has(previousValue)) {
      const option = document.createElement("option")
      option.value = previousValue
      option.textContent = `${labelMap.get(previousValue)} (no permitido)`
      select.appendChild(option)
      select.value = previousValue
      select.disabled = true
    }
  }

  function updateRoles() {
    const departmentSelect = document.getElementById("id_department")
    const roleSelect = document.getElementById("id_role")
    if (!departmentSelect || !roleSelect) return

    const departmentId = departmentSelect.value
    const previousValue = roleSelect.value
    const labelMap = extractLabelMap(roleSelect)

    if (!departmentId) {
      setRoles(roleSelect, [], previousValue, labelMap)
      return
    }

    fetch(`/api/departments/core/${departmentId}/allowed_roles/`, { credentials: "same-origin" })
      .then((res) => (res.ok ? res.json() : []))
      .then((roles) => {
        setRoles(roleSelect, Array.isArray(roles) ? roles : [], previousValue, labelMap)
      })
      .catch(() => {
        setRoles(roleSelect, [], previousValue, labelMap)
      })
  }

  document.addEventListener("DOMContentLoaded", () => {
    const departmentSelect = document.getElementById("id_department")
    if (!departmentSelect) return
    departmentSelect.addEventListener("change", updateRoles)
    updateRoles()
  })
})()
