const FK = {
  API_BASE_URL: window.FK_CONFIG.API_BASE_URL,
  ACCESS_TOKEN_KEY: "fk_access_token",
  REFRESH_TOKEN_KEY: "fk_refresh_token",
};

function getAccessToken() {
  return localStorage.getItem(FK.ACCESS_TOKEN_KEY);
}

function setSession(tokens) {
  localStorage.setItem(FK.ACCESS_TOKEN_KEY, tokens.access_token);
  localStorage.setItem(FK.REFRESH_TOKEN_KEY, tokens.refresh_token);
}

function clearSession() {
  localStorage.removeItem(FK.ACCESS_TOKEN_KEY);
  localStorage.removeItem(FK.REFRESH_TOKEN_KEY);
}

function logout() {
  clearSession();
  window.location.href = resolvePath("login.html");
}

function resolvePath(relativePath) {
  const depth = window.location.pathname.split("/").filter(Boolean).length;
  const inSubdir =
    window.location.pathname.includes("/admin/") ||
    window.location.pathname.includes("/student/");
  if (!inSubdir) {
    return relativePath;
  }
  return `../${relativePath}`;
}

async function apiFetch(path, options = {}) {
  const headers = {
    "Content-Type": "application/json",
    ...(options.headers || {}),
  };

  const token = getAccessToken();
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const response = await fetch(`${FK.API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  let data = null;
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    data = await response.json();
  }

  if (response.status === 401 && !path.includes("/auth/login")) {
    clearSession();
  }

  if (!response.ok) {
    const message = (data && data.detail) || "Something went wrong";
    throw new Error(typeof message === "string" ? message : JSON.stringify(message));
  }

  return data;
}

async function getCurrentUser() {
  return apiFetch("/auth/me");
}

function redirectAfterLogin(user) {
  if (user.role === "admin") {
    window.location.href = resolvePath("admin/dashboard.html");
    return;
  }
  if (user.role === "student") {
    window.location.href = resolvePath("student/dashboard.html");
    return;
  }
  throw new Error("Your account role is not supported yet.");
}

async function requireAuth(allowedRoles) {
  if (!getAccessToken()) {
    window.location.href = resolvePath("login.html");
    return null;
  }

  try {
    const user = await getCurrentUser();
    if (!allowedRoles.includes(user.role)) {
      redirectAfterLogin(user);
      return null;
    }
    return user;
  } catch (error) {
    clearSession();
    window.location.href = resolvePath("login.html");
    return null;
  }
}

function getLogoSvg(strokeMain = "#6b2c32", strokeAccent = "#c9a24a") {
  return `<svg class="logo-mark" viewBox="0 0 100 100" aria-hidden="true">
    <ellipse cx="50" cy="72" rx="34" ry="10" fill="none" stroke="${strokeMain}" stroke-width="2"/>
    <path d="M22 58 Q22 28 50 28 Q78 28 78 58" fill="none" stroke="${strokeMain}" stroke-width="2"/>
    <path d="M35 28 Q35 8 50 8 Q65 8 65 28" fill="none" stroke="${strokeMain}" stroke-width="2"/>
    <path d="M44 48 C46 54 54 54 56 48" fill="none" stroke="${strokeAccent}" stroke-width="2"/>
    <path d="M50 42 V48" stroke="${strokeAccent}" stroke-width="2"/>
  </svg>`;
}

function renderBrandHeader(container) {
  container.innerHTML = `
    ${getLogoSvg()}
    <div class="brand-name">Favor's Kitchen</div>
    <div class="brand-tagline">COOK • LEARN • ENJOY</div>
  `;
}

function renderAdminSidebar(container, activePage) {
  const navItems = [
    { id: "dashboard", label: "Dashboard", href: "dashboard.html" },
    { id: "curriculum", label: "Curriculum", href: "curriculum.html" },
    { id: "recipes", label: "Recipes", href: "recipes.html" },
    { id: "classes", label: "Classes", href: "#" },
    { id: "students", label: "Students", href: "#" },
  ];

  const navLinks = navItems
    .map(
      (item) =>
        `<a href="${item.href}" class="${item.id === activePage ? "active" : ""}">${item.label}</a>`
    )
    .join("");

  container.innerHTML = `
    <div class="sidebar-brand">
      ${getLogoSvg("#e2c06a", "#c9a24a")}
      <div class="brand-name">Favor's Kitchen</div>
      <div class="brand-tagline">COOK • LEARN • ENJOY</div>
    </div>
    <nav class="sidebar-nav" aria-label="Admin navigation">${navLinks}</nav>
    <div class="sidebar-footer">
      <a href="#">Settings</a>
      <button type="button" id="logout-btn">Log out</button>
    </div>
  `;

  const logoutBtn = container.querySelector("#logout-btn");
  if (logoutBtn) {
    logoutBtn.addEventListener("click", logout);
  }
}

function showAlert(container, message, type = "error") {
  container.textContent = message;
  container.className = `alert alert-${type}`;
  container.classList.remove("hidden");
}

function hideAlert(container) {
  container.classList.add("hidden");
  container.textContent = "";
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text == null ? "" : String(text);
  return div.innerHTML;
}

function formatDate(isoString) {
  const date = new Date(isoString);
  return date.toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

function formatMinutes(minutes) {
  if (!minutes) {
    return "—";
  }
  return `${minutes} min`;
}

function debounce(fn, delay) {
  let timeoutId;
  return function debounced(...args) {
    clearTimeout(timeoutId);
    timeoutId = setTimeout(function () {
      fn.apply(this, args);
    }, delay);
  };
}

function bindModalDismiss(overlay, closeFn) {
  overlay.addEventListener("click", function (event) {
    if (event.target === overlay) {
      closeFn();
    }
  });
}

function bindFilterChips(chips, onChange) {
  chips.forEach(function (chip) {
    chip.addEventListener("click", function () {
      chips.forEach(function (entry) {
        entry.classList.remove("active");
      });
      chip.classList.add("active");
      onChange(chip);
    });
  });
}

// Generic type-ahead combobox engine backing any "search an API, pick or create
// one result" field. `options`:
//   idKey, labelKey       - fields on each result item holding id/display text
//   fetchResults(query)   -> Promise<item[]>
//   metaText(item)        -> optional secondary text shown next to the label
//   createResult(query)   -> optional Promise<item>; omit to disable "+ Create"
//   emptyHint             -> placeholder text shown before typing
// Root element must contain: input.combobox-input, .combobox-menu, input.combobox-id
function initSearchCombobox(root, options) {
  const {
    idKey,
    labelKey,
    fetchResults,
    metaText = () => null,
    createResult = null,
    emptyHint = "Type to search",
  } = options;

  const input = root.querySelector(".combobox-input");
  const menu = root.querySelector(".combobox-menu");
  const idInput = root.querySelector(".combobox-id");
  let selected = { id: "", label: "" };

  function closeMenu() {
    menu.classList.add("hidden");
  }

  function openMenu() {
    menu.classList.remove("hidden");
  }

  function setSelection(nextSelection) {
    selected = {
      id: nextSelection.id || "",
      label: nextSelection.label || "",
    };
    idInput.value = selected.id;
    input.value = selected.label;
    closeMenu();
  }

  function clearSelection() {
    selected = { id: "", label: "" };
    idInput.value = "";
    input.value = "";
    menu.innerHTML = "";
    closeMenu();
  }

  function renderMenu(items, query) {
    const trimmedQuery = query.trim();

    if (!trimmedQuery) {
      menu.innerHTML = `<div class="combobox-empty">${escapeHtml(emptyHint)}</div>`;
      openMenu();
      return;
    }

    let html = "";
    if (items.length) {
      html += items
        .map(function (item) {
          const meta = metaText(item)
            ? `<span class="combobox-option-meta">${escapeHtml(metaText(item))}</span>`
            : "";
          return `
            <button type="button" class="combobox-option" data-id="${item[idKey]}">
              <span class="combobox-option-name">${escapeHtml(item[labelKey])}</span>
              ${meta}
            </button>
          `;
        })
        .join("");
    } else {
      html += '<div class="combobox-empty">No matches found</div>';
    }

    if (createResult) {
      html += `
        <button type="button" class="combobox-create" data-create="true">
          + Create "${escapeHtml(trimmedQuery)}"
        </button>
      `;
    }

    menu.innerHTML = html;
    openMenu();

    menu.querySelectorAll(".combobox-option").forEach(function (option) {
      option.addEventListener("click", function () {
        setSelection({
          id: option.dataset.id,
          label: option.querySelector(".combobox-option-name").textContent,
        });
      });
    });

    const createButton = menu.querySelector(".combobox-create");
    if (createButton) {
      createButton.addEventListener("click", async function () {
        try {
          createButton.disabled = true;
          const created = await createResult(trimmedQuery);
          setSelection({ id: created[idKey], label: created[labelKey] });
        } catch (error) {
          menu.innerHTML = `<div class="combobox-empty">${escapeHtml(error.message)}</div>`;
          openMenu();
        }
      });
    }
  }

  const search = debounce(async function () {
    const query = input.value.trim();
    selected = { id: "", label: query };
    idInput.value = "";

    if (!query) {
      menu.innerHTML = "";
      closeMenu();
      return;
    }

    menu.innerHTML = '<div class="combobox-loading">Searching...</div>';
    openMenu();

    try {
      const items = await fetchResults(query);
      renderMenu(items, query);
    } catch (error) {
      menu.innerHTML = `<div class="combobox-empty">${escapeHtml(error.message)}</div>`;
      openMenu();
    }
  }, 300);

  input.addEventListener("input", search);
  input.addEventListener("focus", function () {
    if (input.value.trim()) {
      search();
    }
  });

  document.addEventListener("click", function (event) {
    if (!root.contains(event.target)) {
      closeMenu();
    }
  });

  return {
    getSelection: function () {
      return { id: idInput.value || null, label: input.value.trim() || null };
    },
    setSelection: setSelection,
    clear: clearSelection,
  };
}

// Ingredient-picker: thin config wrapper around initSearchCombobox.
function initIngredientCombobox(root) {
  const engine = initSearchCombobox(root, {
    idKey: "ingredient_id",
    labelKey: "name",
    metaText: (item) => item.category,
    emptyHint: "Type to search ingredients",
    fetchResults: async function (query) {
      const params = new URLSearchParams({ search: query, limit: "20" });
      const data = await apiFetch(`/ingredients/?${params.toString()}`);
      return data.items;
    },
    createResult: async function (query) {
      return apiFetch("/ingredients/", {
        method: "POST",
        body: JSON.stringify({ name: query }),
      });
    },
  });

  return {
    getSelection: function () {
      const selection = engine.getSelection();
      return { ingredient_id: selection.id, name: selection.label };
    },
    setSelection: function (nextSelection) {
      engine.setSelection({
        id: nextSelection.ingredient_id,
        label: nextSelection.name,
      });
    },
    clear: engine.clear,
  };
}

// Generic up/down/remove wiring for a repeatable row inside `container`.
// `row` must contain the four buttons matching the selectors below.
// `onReorder` (optional) fires after a move, e.g. to renumber rows.
function bindRowReorder(container, row, options = {}) {
  const { onReorder = () => {}, onRemove = () => {} } = options;

  const upBtn = row.querySelector(".row-move-up");
  const downBtn = row.querySelector(".row-move-down");
  const removeBtn = row.querySelector(".row-remove");

  if (upBtn) {
    upBtn.addEventListener("click", function () {
      const previous = row.previousElementSibling;
      if (previous) {
        container.insertBefore(row, previous);
        onReorder();
      }
    });
  }

  if (downBtn) {
    downBtn.addEventListener("click", function () {
      const next = row.nextElementSibling;
      if (next) {
        container.insertBefore(next, row);
        onReorder();
      }
    });
  }

  if (removeBtn) {
    removeBtn.addEventListener("click", function () {
      row.remove();
      onRemove();
      onReorder();
    });
  }
}

function getResetPasswordUrl() {
  const relative = resolvePath("reset-password.html");
  const basePath = window.location.pathname.replace(/[^/]+$/, "");
  return `${window.location.origin}${basePath}${relative.replace(/^\.\.\//, "")}`;
}

function parseHashParams() {
  const hash = window.location.hash.startsWith("#")
    ? window.location.hash.slice(1)
    : window.location.hash;
  return new URLSearchParams(hash);
}
