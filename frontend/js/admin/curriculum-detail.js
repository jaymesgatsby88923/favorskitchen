document.addEventListener("DOMContentLoaded", async function () {
  const user = await requireAuth(["admin"]);
  if (!user) {
    return;
  }

  renderAdminSidebar(document.getElementById("admin-sidebar"), "curriculum");

  const params = new URLSearchParams(window.location.search);
  const curriculumId = params.get("curriculum_id");
  if (!curriculumId) {
    window.location.href = "curriculum.html";
    return;
  }

  const state = {
    sections: [],
  };

  const titleEl = document.getElementById("curriculum-title");
  const subtitleEl = document.getElementById("curriculum-subtitle");
  const pageAlert = document.getElementById("page-alert");
  const sectionsList = document.getElementById("sections-list");

  const sectionModal = document.getElementById("section-modal");
  const sectionForm = document.getElementById("section-form");
  const sectionAlert = document.getElementById("section-alert");
  const sectionModalTitle = document.getElementById("section-modal-title");
  const sectionSubmitBtn = document.getElementById("section-submit-btn");
  const editSectionIdInput = document.getElementById("edit-section-id");
  const deleteSectionBtn = document.getElementById("delete-section-btn");

  const topicModal = document.getElementById("topic-modal");
  const topicForm = document.getElementById("topic-form");
  const topicAlert = document.getElementById("topic-alert");
  const topicModalTitle = document.getElementById("topic-modal-title");
  const topicSubmitBtn = document.getElementById("topic-submit-btn");
  const editTopicIdInput = document.getElementById("edit-topic-id");
  const editTopicSectionIdInput = document.getElementById("edit-topic-section-id");
  const deleteTopicBtn = document.getElementById("delete-topic-btn");

  const recipeCombobox = initSearchCombobox(document.querySelector("[data-recipe-combobox]"), {
    idKey: "recipe_id",
    labelKey: "name",
    emptyHint: "Type to search recipes",
    fetchResults: async function (query) {
      const searchParams = new URLSearchParams({ search: query, limit: "20" });
      const data = await apiFetch(`/recipes/?${searchParams.toString()}`);
      return data.items;
    },
  });

  function statusLabel(status) {
    return status.charAt(0).toUpperCase() + status.slice(1);
  }

  function findSection(sectionId) {
    return state.sections.find(function (section) {
      return section.section_id === sectionId;
    });
  }

  function findTopic(topicId) {
    for (const section of state.sections) {
      const topic = section.topics.find(function (entry) {
        return entry.topic_id === topicId;
      });
      if (topic) {
        return { section, topic };
      }
    }
    return null;
  }

  function renderTopicRow(topic) {
    const statusClass = topic.status === "published" ? "published" : "draft";
    const recipeLink = topic.recipe_id
      ? `<a class="text-link" href="recipes.html?recipe_id=${topic.recipe_id}">${escapeHtml(topic.recipe_name || "Recipe")}</a>`
      : "";

    return `
      <div class="syllabus-topic-row" data-id="${topic.topic_id}">
        <div class="syllabus-topic-main">
          <span class="status-badge ${statusClass}">${statusLabel(topic.status)}</span>
          <span class="syllabus-topic-title">${escapeHtml(topic.title)}</span>
          ${recipeLink}
        </div>
        <div class="row-actions">
          <button type="button" class="btn btn-secondary row-move-up" aria-label="Move topic up">&uarr;</button>
          <button type="button" class="btn btn-secondary row-move-down" aria-label="Move topic down">&darr;</button>
          <button type="button" class="btn btn-secondary syllabus-edit-topic" aria-label="Edit topic">Edit</button>
        </div>
      </div>
    `;
  }

  function renderSectionCard(section) {
    const statusClass = section.status === "published" ? "published" : "draft";
    const description = section.description
      ? `<p class="syllabus-section-description">${escapeHtml(section.description)}</p>`
      : "";
    const topicsHtml = section.topics.map(renderTopicRow).join("");

    return `
      <div class="syllabus-section" data-id="${section.section_id}">
        <div class="syllabus-section-header">
          <div class="syllabus-section-heading-text">
            <span class="status-badge ${statusClass}">${statusLabel(section.status)}</span>
            <h3>${escapeHtml(section.title)}</h3>
          </div>
          <div class="row-actions">
            <button type="button" class="btn btn-secondary row-move-up" aria-label="Move section up">&uarr;</button>
            <button type="button" class="btn btn-secondary row-move-down" aria-label="Move section down">&darr;</button>
            <button type="button" class="btn btn-secondary syllabus-edit-section" aria-label="Edit section">Edit</button>
          </div>
        </div>
        ${description}
        <div class="syllabus-topics" data-section-id="${section.section_id}">
          ${topicsHtml}
        </div>
        <button type="button" class="btn btn-secondary syllabus-add-topic" data-section-id="${section.section_id}">+ Add topic</button>
      </div>
    `;
  }

  function persistOrder(container, rowSelector, items, idKey, patchFn) {
    const rows = Array.from(container.querySelectorAll(`:scope > ${rowSelector}`));
    rows.forEach(function (row, index) {
      const item = items.find(function (entry) {
        return entry[idKey] === row.dataset.id;
      });
      if (item && item.sort_order !== index) {
        item.sort_order = index;
        patchFn(item, index);
      }
    });
  }

  function bindReorderControls() {
    sectionsList.querySelectorAll(".syllabus-section").forEach(function (card) {
      bindRowReorder(sectionsList, card, {
        onReorder: function () {
          persistOrder(sectionsList, ".syllabus-section", state.sections, "section_id", function (item, index) {
            apiFetch(`/sections/${item.section_id}`, {
              method: "PATCH",
              body: JSON.stringify({ sort_order: index }),
            }).catch(function (error) {
              showAlert(pageAlert, error.message);
            });
          });
        },
      });
    });

    sectionsList.querySelectorAll(".syllabus-topics").forEach(function (topicsContainer) {
      const sectionId = topicsContainer.dataset.sectionId;
      const section = findSection(sectionId);

      topicsContainer.querySelectorAll(".syllabus-topic-row").forEach(function (row) {
        bindRowReorder(topicsContainer, row, {
          onReorder: function () {
            persistOrder(topicsContainer, ".syllabus-topic-row", section.topics, "topic_id", function (item, index) {
              apiFetch(`/topics/${item.topic_id}`, {
                method: "PATCH",
                body: JSON.stringify({ sort_order: index }),
              }).catch(function (error) {
                showAlert(pageAlert, error.message);
              });
            });
          },
        });
      });
    });
  }

  function bindRowActions() {
    sectionsList.querySelectorAll(".syllabus-edit-section").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const sectionId = btn.closest(".syllabus-section").dataset.id;
        openSectionModal(findSection(sectionId));
      });
    });

    sectionsList.querySelectorAll(".syllabus-add-topic").forEach(function (btn) {
      btn.addEventListener("click", function () {
        openTopicModal(btn.dataset.sectionId, null);
      });
    });

    sectionsList.querySelectorAll(".syllabus-edit-topic").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const row = btn.closest(".syllabus-topic-row");
        const sectionId = row.closest(".syllabus-topics").dataset.sectionId;
        const found = findTopic(row.dataset.id);
        openTopicModal(sectionId, found ? found.topic : null);
      });
    });
  }

  function renderSections() {
    if (!state.sections.length) {
      sectionsList.innerHTML = '<div class="data-table-empty">No sections yet. Add one to start the syllabus.</div>';
      return;
    }

    sectionsList.innerHTML = state.sections.map(renderSectionCard).join("");
    bindRowActions();
    bindReorderControls();
  }

  async function loadAll() {
    hideAlert(pageAlert);
    sectionsList.innerHTML = '<div class="data-table-loading">Loading syllabus...</div>';

    try {
      const [curriculum, sections] = await Promise.all([
        apiFetch(`/curricula/${curriculumId}`),
        apiFetch(`/curricula/${curriculumId}/sections`),
      ]);

      titleEl.textContent = curriculum.name;
      subtitleEl.textContent = `Manage sections and topics for this curriculum's syllabus`;
      state.sections = sections;
      renderSections();
    } catch (error) {
      sectionsList.innerHTML = "";
      showAlert(pageAlert, error.message);
    }
  }

  function openSectionModal(section) {
    hideAlert(sectionAlert);
    sectionForm.reset();

    if (section) {
      editSectionIdInput.value = section.section_id;
      sectionModalTitle.textContent = "Edit section";
      sectionSubmitBtn.textContent = "Save changes";
      deleteSectionBtn.classList.remove("hidden");
      document.getElementById("section-title").value = section.title;
      document.getElementById("section-description").value = section.description || "";
      document.getElementById("section-status").value = section.status;
    } else {
      editSectionIdInput.value = "";
      sectionModalTitle.textContent = "Create section";
      sectionSubmitBtn.textContent = "Create";
      deleteSectionBtn.classList.add("hidden");
    }

    sectionModal.classList.remove("hidden");
  }

  function closeSectionModal() {
    sectionModal.classList.add("hidden");
    editSectionIdInput.value = "";
  }

  function openTopicModal(sectionId, topic) {
    hideAlert(topicAlert);
    topicForm.reset();
    editTopicSectionIdInput.value = sectionId;

    if (topic) {
      editTopicIdInput.value = topic.topic_id;
      topicModalTitle.textContent = "Edit topic";
      topicSubmitBtn.textContent = "Save changes";
      deleteTopicBtn.classList.remove("hidden");
      document.getElementById("topic-title").value = topic.title;
      document.getElementById("topic-info").value = topic.info || "";
      document.getElementById("topic-status").value = topic.status;
      if (topic.recipe_id) {
        recipeCombobox.setSelection({ id: topic.recipe_id, label: topic.recipe_name || "" });
      } else {
        recipeCombobox.clear();
      }
    } else {
      editTopicIdInput.value = "";
      topicModalTitle.textContent = "Create topic";
      topicSubmitBtn.textContent = "Create";
      deleteTopicBtn.classList.add("hidden");
      recipeCombobox.clear();
    }

    topicModal.classList.remove("hidden");
  }

  function closeTopicModal() {
    topicModal.classList.add("hidden");
    editTopicIdInput.value = "";
    editTopicSectionIdInput.value = "";
    recipeCombobox.clear();
  }

  document.getElementById("add-section-btn").addEventListener("click", function () {
    openSectionModal(null);
  });
  document.getElementById("section-cancel-btn").addEventListener("click", closeSectionModal);
  document.getElementById("topic-cancel-btn").addEventListener("click", closeTopicModal);
  document.getElementById("topic-recipe-clear").addEventListener("click", function () {
    recipeCombobox.clear();
  });
  bindModalDismiss(sectionModal, closeSectionModal);
  bindModalDismiss(topicModal, closeTopicModal);

  sectionForm.addEventListener("submit", async function (event) {
    event.preventDefault();
    hideAlert(sectionAlert);
    sectionSubmitBtn.disabled = true;

    const formData = new FormData(sectionForm);
    const sectionId = editSectionIdInput.value;
    const isEdit = Boolean(sectionId);
    const payload = {
      title: formData.get("title"),
      description: formData.get("description") || null,
      status: formData.get("status"),
    };
    if (!isEdit) {
      payload.sort_order = state.sections.length;
    }

    try {
      if (isEdit) {
        await apiFetch(`/sections/${sectionId}`, {
          method: "PATCH",
          body: JSON.stringify(payload),
        });
      } else {
        await apiFetch(`/curricula/${curriculumId}/sections`, {
          method: "POST",
          body: JSON.stringify(payload),
        });
      }

      closeSectionModal();
      await loadAll();
    } catch (error) {
      showAlert(sectionAlert, error.message);
    } finally {
      sectionSubmitBtn.disabled = false;
    }
  });

  deleteSectionBtn.addEventListener("click", async function () {
    const sectionId = editSectionIdInput.value;
    if (!sectionId) {
      return;
    }

    const confirmed = window.confirm("Delete this section and all of its topics? This cannot be undone.");
    if (!confirmed) {
      return;
    }

    hideAlert(sectionAlert);
    deleteSectionBtn.disabled = true;

    try {
      await apiFetch(`/sections/${sectionId}`, { method: "DELETE" });
      closeSectionModal();
      await loadAll();
    } catch (error) {
      showAlert(sectionAlert, error.message);
    } finally {
      deleteSectionBtn.disabled = false;
    }
  });

  topicForm.addEventListener("submit", async function (event) {
    event.preventDefault();
    hideAlert(topicAlert);
    topicSubmitBtn.disabled = true;

    const formData = new FormData(topicForm);
    const topicId = editTopicIdInput.value;
    const sectionId = editTopicSectionIdInput.value;
    const isEdit = Boolean(topicId);
    const selection = recipeCombobox.getSelection();
    const payload = {
      title: formData.get("title"),
      info: formData.get("info") || null,
      recipe_id: selection.id || null,
      status: formData.get("status"),
    };
    if (!isEdit) {
      const section = findSection(sectionId);
      payload.sort_order = section ? section.topics.length : 0;
    }

    try {
      if (isEdit) {
        await apiFetch(`/topics/${topicId}`, {
          method: "PATCH",
          body: JSON.stringify(payload),
        });
      } else {
        await apiFetch(`/sections/${sectionId}/topics`, {
          method: "POST",
          body: JSON.stringify(payload),
        });
      }

      closeTopicModal();
      await loadAll();
    } catch (error) {
      showAlert(topicAlert, error.message);
    } finally {
      topicSubmitBtn.disabled = false;
    }
  });

  deleteTopicBtn.addEventListener("click", async function () {
    const topicId = editTopicIdInput.value;
    if (!topicId) {
      return;
    }

    const confirmed = window.confirm("Delete this topic? This cannot be undone.");
    if (!confirmed) {
      return;
    }

    hideAlert(topicAlert);
    deleteTopicBtn.disabled = true;

    try {
      await apiFetch(`/topics/${topicId}`, { method: "DELETE" });
      closeTopicModal();
      await loadAll();
    } catch (error) {
      showAlert(topicAlert, error.message);
    } finally {
      deleteTopicBtn.disabled = false;
    }
  });

  await loadAll();
});
