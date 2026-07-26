document.addEventListener('DOMContentLoaded', () => {
    // DOM Elements - URLs
    const shortenForm = document.getElementById('shortenForm');
    const longUrlInput = document.getElementById('longUrl');
    const toggleAliasBtn = document.getElementById('toggleAliasBtn');
    const aliasInputWrapper = document.getElementById('aliasInputWrapper');
    const customAliasInput = document.getElementById('customAlias');
    const arrowIcon = toggleAliasBtn.querySelector('.arrow-icon');
    const submitBtn = document.getElementById('submitBtn');
    const searchInput = document.getElementById('searchInput');
    const urlTableBody = document.getElementById('urlTableBody');
    const emptyRow = document.getElementById('emptyRow');
    const totalCountBadge = document.getElementById('totalCountBadge');
    const toastContainer = document.getElementById('toastContainer');
    
    // DOM Elements - Collections
    const linkCollectionSelect = document.getElementById('linkCollection');
    const filterCollectionSelect = document.getElementById('filterCollection');
    const collectionForm = document.getElementById('collectionForm');
    const collectionNameInput = document.getElementById('collectionName');
    const collectionsList = document.getElementById('collectionsList');
    
    // Base State
    let savedUrls = [];
    let savedCollections = [];
    let activeCollectionFilter = '';
    
    // Update Custom Alias Domain Prefix dynamically
    const domainPrefix = document.getElementById('domainPrefix');
    if (domainPrefix) {
        domainPrefix.textContent = window.location.host + '/';
    }
    
    // Toggle Custom Alias Fields
    toggleAliasBtn.addEventListener('click', () => {
        const isHidden = aliasInputWrapper.classList.contains('hidden');
        if (isHidden) {
            aliasInputWrapper.classList.remove('hidden');
            setTimeout(() => {
                aliasInputWrapper.classList.add('show');
                arrowIcon.classList.add('active');
            }, 10);
        } else {
            aliasInputWrapper.classList.remove('show');
            arrowIcon.classList.remove('active');
            setTimeout(() => {
                aliasInputWrapper.classList.add('hidden');
                customAliasInput.value = '';
            }, 300);
        }
    });

    // -------------------------------------------------------------
    // COLLECTIONS MANAGEMENT FUNCTIONS
    // -------------------------------------------------------------

    // Load Collections
    async function loadCollections() {
        try {
            const response = await fetch('/api/collections');
            if (!response.ok) throw new Error('Failed to fetch collections');
            
            savedCollections = await response.json();
            renderCollectionsUI();
        } catch (error) {
            console.error('Error loading collections:', error);
            showToast('Could not load collections.', 'error');
        }
    }

    // Render Collections selectors and directory manager
    function renderCollectionsUI() {
        // 1. Render selectors options (shorten form & filter select)
        const currentSelectedLinkVal = linkCollectionSelect.value;
        const currentSelectedFilterVal = filterCollectionSelect.value;
        
        // Reset shorten form dropdown options
        linkCollectionSelect.innerHTML = '<option value="">-- No Collection / Folder --</option>';
        savedCollections.forEach(col => {
            const opt = document.createElement('option');
            opt.value = col.id;
            opt.textContent = col.name;
            linkCollectionSelect.appendChild(opt);
        });
        linkCollectionSelect.value = currentSelectedLinkVal;
        
        // Reset list filter dropdown options
        filterCollectionSelect.innerHTML = '<option value="">All Collections</option>';
        savedCollections.forEach(col => {
            const opt = document.createElement('option');
            opt.value = col.id;
            opt.textContent = col.name;
            filterCollectionSelect.appendChild(opt);
        });
        filterCollectionSelect.value = currentSelectedFilterVal;

        // 2. Render folder directory list
        collectionsList.innerHTML = '';
        if (savedCollections.length === 0) {
            collectionsList.innerHTML = '<li class="no-col-tag" style="text-align:center; padding:1rem 0;">No collections created yet.</li>';
            return;
        }

        savedCollections.forEach(col => {
            const li = document.createElement('li');
            li.className = 'collection-item';
            li.innerHTML = `
                <div class="collection-name-wrapper" title="${escapeHtml(col.name)}">
                    <i class="fa-regular fa-folder-open folder-icon"></i>
                    <span>${escapeHtml(col.name)}</span>
                </div>
                <div class="collection-meta">
                    <span class="link-count-badge">${col.link_count} links</span>
                    <button class="btn-delete-col" data-id="${col.id}" data-name="${escapeHtml(col.name)}" title="Delete Collection">
                        <i class="fa-regular fa-trash-can"></i>
                    </button>
                </div>
            `;

            // Wire delete folder behavior
            li.querySelector('.btn-delete-col').addEventListener('click', async (e) => {
                const id = e.currentTarget.getAttribute('data-id');
                const name = e.currentTarget.getAttribute('data-name');
                if (confirm(`Are you sure you want to delete the collection "${name}"?\nWARNING: This will delete ALL shortened links inside this collection too!`)) {
                    await deleteCollection(id);
                }
            });

            collectionsList.appendChild(li);
        });
    }

    // Submit Create Collection
    collectionForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const name = collectionNameInput.value.trim();
        if (!name) return;

        try {
            const response = await fetch('/api/collections', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({ name })
            });

            const data = await response.json();
            if (!response.ok) {
                throw new Error(data.detail || 'Failed to create collection');
            }

            showToast(`Collection "${name}" created.`, 'success');
            collectionNameInput.value = '';
            await loadCollections();
        } catch (error) {
            console.error('Error creating collection:', error);
            showToast(error.message, 'error');
        }
    });

    // Delete Collection API Connect
    async function deleteCollection(id) {
        try {
            const response = await fetch(`/api/collections/${id}`, {
                method: 'DELETE'
            });

            const data = await response.json();
            if (!response.ok) {
                throw new Error(data.detail || 'Failed to delete collection');
            }

            showToast('Collection and its links deleted.', 'success');
            
            // If the deleted collection was the active filter, reset it
            if (activeCollectionFilter === id.toString()) {
                activeCollectionFilter = '';
                filterCollectionSelect.value = '';
            }

            await loadCollections();
            await loadUrls(); // reload URLs since links were cascade deleted
        } catch (error) {
            console.error('Error deleting collection:', error);
            showToast(error.message, 'error');
        }
    }

    // -------------------------------------------------------------
    // URL MANAGEMENT FUNCTIONS
    // -------------------------------------------------------------

    // Fetch and Load Saved Links
    async function loadUrls() {
        try {
            const response = await fetch('/api/urls');
            if (!response.ok) throw new Error('Failed to fetch URLs');
            
            savedUrls = await response.json();
            applyFilters();
        } catch (error) {
            console.error('Error loading URLs:', error);
            showToast('Could not load saved URLs.', 'error');
        }
    }

    // Apply filters and searches, then render table
    function applyFilters() {
        const query = searchInput.value.toLowerCase().trim();
        
        const filtered = savedUrls.filter(item => {
            // Filter by selected collection
            if (activeCollectionFilter) {
                const matchesCollection = item.collection_id == activeCollectionFilter;
                if (!matchesCollection) return false;
            }
            
            // Filter by search query
            const matchesSearch = item.original_url.toLowerCase().includes(query) || 
                                 item.short_code.toLowerCase().includes(query) ||
                                 (item.collection_name && item.collection_name.toLowerCase().includes(query));
            return matchesSearch;
        });
        
        renderTable(filtered);
    }

    // Render Table Data
    function renderTable(urls) {
        // Clear previous rows except empty state
        const rows = urlTableBody.querySelectorAll('tr:not(#emptyRow)');
        rows.forEach(row => row.remove());
        
        // Update Count Badge
        totalCountBadge.textContent = `${urls.length} saved`;
        
        if (urls.length === 0) {
            emptyRow.classList.remove('hidden');
            return;
        }
        
        emptyRow.classList.add('hidden');
        
        urls.forEach(item => {
            const tr = document.createElement('tr');
            tr.setAttribute('data-code', item.short_code);
            
            // Format creation date
            const date = new Date(item.created_at);
            const formattedDate = date.toLocaleDateString(undefined, { 
                month: 'short', 
                day: 'numeric', 
                year: 'numeric' 
            });

            // Format Collection Label
            const collectionLabel = item.collection_name 
                ? `<span class="col-tag" title="${escapeHtml(item.collection_name)}">${escapeHtml(item.collection_name)}</span>` 
                : `<span class="no-col-tag">—</span>`;
            
            tr.innerHTML = `
                <td>
                    <div class="original-url-cell" title="${escapeHtml(item.original_url)}">
                        <a href="${escapeHtml(item.original_url)}" target="_blank" rel="noopener noreferrer">
                            ${escapeHtml(item.original_url)}
                        </a>
                    </div>
                </td>
                <td>
                    <a href="${escapeHtml(item.short_url)}" target="_blank" class="short-url-link" rel="noopener noreferrer">
                        ${escapeHtml(item.short_url.replace(/^https?:\/\//, ''))}
                        <i class="fa-solid fa-arrow-up-right-from-square" style="font-size:0.75rem;"></i>
                    </a>
                </td>
                <td>
                    ${collectionLabel}
                </td>
                <td class="text-center">
                    <span class="clicks-badge">${item.clicks}</span>
                </td>
                <td class="text-center">
                    <span class="date-text" title="${date.toLocaleString()}">${formattedDate}</span>
                </td>
                <td>
                    <div class="action-buttons">
                        <button class="btn-action btn-copy" title="Copy shortened link" data-url="${escapeHtml(item.short_url)}">
                            <i class="fa-regular fa-copy"></i>
                        </button>
                        <button class="btn-action btn-share" title="Copy share message" data-message="${escapeHtml(item.share_message)}">
                            <i class="fa-regular fa-comment-dots"></i>
                        </button>
                        <button class="btn-action btn-delete" title="Delete link mapping" data-code="${escapeHtml(item.short_code)}">
                            <i class="fa-regular fa-trash-can"></i>
                        </button>
                    </div>
                </td>
            `;
            
            // Wire up copy short link button
            tr.querySelector('.btn-copy').addEventListener('click', (e) => {
                const btn = e.currentTarget;
                const url = btn.getAttribute('data-url');
                navigator.clipboard.writeText(url).then(() => {
                    showToast('Short URL copied to clipboard!', 'success');
                    const icon = btn.querySelector('i');
                    icon.className = 'fa-solid fa-check';
                    btn.style.color = 'var(--accent-cyan)';
                    setTimeout(() => {
                        icon.className = 'fa-regular fa-copy';
                        btn.style.color = '';
                    }, 2000);
                }).catch(() => {
                    showToast('Failed to copy link.', 'error');
                });
            });

            // Wire up copy share message button
            tr.querySelector('.btn-share').addEventListener('click', (e) => {
                const btn = e.currentTarget;
                const msg = btn.getAttribute('data-message');
                navigator.clipboard.writeText(msg).then(() => {
                    showToast('Share message copied!', 'success');
                    const icon = btn.querySelector('i');
                    icon.className = 'fa-solid fa-check';
                    btn.style.color = 'var(--accent-cyan)';
                    setTimeout(() => {
                        icon.className = 'fa-regular fa-comment-dots';
                        btn.style.color = '';
                    }, 2000);
                }).catch(() => {
                    showToast('Failed to copy share message.', 'error');
                });
            });
            
            // Wire up delete link button
            tr.querySelector('.btn-delete').addEventListener('click', async (e) => {
                const code = e.currentTarget.getAttribute('data-code');
                if (confirm('Are you sure you want to delete this short URL?')) {
                    await deleteUrl(code);
                }
            });
            
            urlTableBody.appendChild(tr);
        });
    }

    // Shorten Form Submission Handler
    shortenForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        
        const longUrl = longUrlInput.value.trim();
        const customAlias = customAliasInput.value.trim();
        const colVal = linkCollectionSelect.value;
        const collectionId = colVal ? parseInt(colVal, 10) : null;
        
        if (!longUrl) return;
        
        submitBtn.disabled = true;
        const defaultBtnText = submitBtn.innerHTML;
        submitBtn.innerHTML = `<span>Shortening...</span> <i class="fa-solid fa-spinner fa-spin"></i>`;
        
        try {
            const response = await fetch('/api/shorten', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({
                    long_url: longUrl,
                    custom_alias: customAlias || null,
                    collection_id: collectionId
                })
            });
            
            const data = await response.json();
            
            if (!response.ok) {
                throw new Error(data.detail || 'Failed to shorten URL');
            }
            
            showToast('Short URL generated successfully!', 'success');
            
            // Reset input values
            longUrlInput.value = '';
            customAliasInput.value = '';
            linkCollectionSelect.value = '';
            
            // Hide custom alias panel if it was open
            if (aliasInputWrapper.classList.contains('show')) {
                toggleAliasBtn.click();
            }
            
            // Refresh saved lists
            await loadCollections(); // reload count numbers
            await loadUrls();
        } catch (error) {
            console.error('Error shortening URL:', error);
            showToast(error.message, 'error');
        } finally {
            submitBtn.disabled = false;
            submitBtn.innerHTML = defaultBtnText;
        }
    });

    // Delete URL Mapping API Connection
    async function deleteUrl(code) {
        try {
            const response = await fetch(`/api/urls/${code}`, {
                method: 'DELETE'
            });
            
            if (!response.ok) {
                const data = await response.json();
                throw new Error(data.detail || 'Failed to delete mapping');
            }
            
            showToast('Link mapping deleted successfully.', 'success');
            await loadCollections(); // reload link counts in folders
            await loadUrls();
        } catch (error) {
            console.error('Error deleting URL:', error);
            showToast(error.message, 'error');
        }
    }

    // Client Side Search Filter
    searchInput.addEventListener('input', () => {
        applyFilters();
    });

    // Dropdown Collection Filter
    filterCollectionSelect.addEventListener('change', (e) => {
        activeCollectionFilter = e.target.value;
        applyFilters();
    });

    // Toast Generator Helper
    function showToast(message, type = 'info') {
        const toast = document.createElement('div');
        toast.className = `toast toast-${type}`;
        
        let iconClass = 'fa-circle-info';
        if (type === 'success') iconClass = 'fa-circle-check';
        if (type === 'error') iconClass = 'fa-circle-exclamation';
        
        toast.innerHTML = `
            <i class="fa-solid ${iconClass} toast-icon"></i>
            <span class="toast-message">${escapeHtml(message)}</span>
        `;
        
        toastContainer.appendChild(toast);
        
        setTimeout(() => {
            toast.style.animation = 'slideIn 0.3s cubic-bezier(0.16, 1, 0.3, 1) reverse forwards';
            toast.addEventListener('animationend', () => {
                toast.remove();
            });
        }, 3500);
    }

    // Helper: Escape HTML strings to prevent XSS
    function escapeHtml(str) {
        if (!str) return '';
        return str
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#039;');
    }

    // Initial Load
    async function init() {
        await loadCollections();
        await loadUrls();
    }
    
    init();
});
