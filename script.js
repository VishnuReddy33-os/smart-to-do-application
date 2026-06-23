/**
 * SMART TO-DO LIST MANAGER - JavaScript (Fixed)
 *
 * Fixes applied:
 *  - FIX 5: Status update no longer reloads the page; updates stats in-place via AJAX
 *  - FIX 6: Notification badge now reflects real overdue task count
 */

document.addEventListener('DOMContentLoaded', function () {
    'use strict';

    // ============================================
    // 1. SIDEBAR TOGGLE
    // ============================================
    const sidebarToggle = document.getElementById('sidebarToggle');
    const sidebar = document.getElementById('sidebar');

    if (sidebarToggle && sidebar) {
        sidebarToggle.addEventListener('click', function () {
            sidebar.classList.toggle('open');
            createOverlay();
        });
    }

    function createOverlay() {
        let overlay = document.querySelector('.sidebar-overlay');
        if (!overlay) {
            overlay = document.createElement('div');
            overlay.className = 'sidebar-overlay';
            document.body.appendChild(overlay);
        }

        if (sidebar.classList.contains('open')) {
            overlay.classList.add('show');
            overlay.addEventListener('click', function () {
                sidebar.classList.remove('open');
                overlay.classList.remove('show');
            });
        } else {
            overlay.classList.remove('show');
        }
    }

    // ============================================
    // 2. DARK MODE TOGGLE
    // ============================================
    const themeToggle = document.getElementById('themeToggle');
    const htmlElement = document.documentElement;

    const savedTheme = localStorage.getItem('theme') || 'light';
    htmlElement.setAttribute('data-bs-theme', savedTheme);
    if (themeToggle && savedTheme === 'dark') {
        themeToggle.classList.add('active');
    }

    if (themeToggle) {
        themeToggle.addEventListener('click', function () {
            const currentTheme = htmlElement.getAttribute('data-bs-theme');
            const newTheme = currentTheme === 'light' ? 'dark' : 'light';
            htmlElement.setAttribute('data-bs-theme', newTheme);
            localStorage.setItem('theme', newTheme);
            themeToggle.classList.toggle('active');
        });
    }

    // ============================================
    // 3. STATUS UPDATE (AJAX — no page reload)
    // FIX 5: After a status change, update the
    // dashboard stats in-place instead of reloading.
    // ============================================
    const statusSelects = document.querySelectorAll('.status-select');

    statusSelects.forEach(select => {
        select.addEventListener('change', function () {
            const taskId = this.dataset.taskId;
            const newStatus = this.value;
            const selectEl = this;

            fetch(`/update_status/${taskId}`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ status: newStatus })
            })
            .then(response => response.json())
            .then(data => {
                if (data.success) {
                    // Visual feedback on the row
                    const row = selectEl.closest('tr');
                    if (row) {
                        row.style.transition = 'background 0.3s ease';
                        row.style.background = '#10B98120';
                        setTimeout(() => { row.style.background = ''; }, 1000);
                    }

                    // Update stat cards in-place (no reload)
                    if (data.stats) {
                        updateStatCards(data.stats);
                    }
                } else {
                    alert('Failed to update status. Please try again.');
                }
            })
            .catch(error => {
                console.error('Error:', error);
                alert('An error occurred. Please try again.');
            });
        });
    });

    /**
     * Update the dashboard stat cards without reloading.
     * Matches the IDs added to index.html stat elements.
     */
    function updateStatCards(stats) {
        const map = {
            'stat-total':       stats.total,
            'stat-completed':   stats.completed,
            'stat-pending':     stats.pending,
            'stat-in-progress': stats.in_progress,
            'stat-overdue':     stats.overdue,
            'stat-completion':  stats.completion_percentage + '%'
        };

        for (const [id, value] of Object.entries(map)) {
            const el = document.getElementById(id);
            if (el) el.textContent = value;
        }

        // Update progress bar
        const bar = document.querySelector('.progress-bar');
        const pct = document.querySelector('.progress-percentage');
        if (bar) {
            bar.style.width = stats.completion_percentage + '%';
            bar.setAttribute('aria-valuenow', stats.completion_percentage);
        }
        if (pct) pct.textContent = stats.completion_percentage + '%';

        // FIX 6: Update notification badge with live overdue count
        updateOverdueBadge(stats.overdue);
    }

    // ============================================
    // 4. DELETE TASK
    // ============================================
    const deleteButtons = document.querySelectorAll('.delete-task');
    const deleteModal = document.getElementById('deleteModal');
    const deleteForm = document.getElementById('deleteForm');

    if (deleteButtons.length > 0 && deleteModal) {
        deleteButtons.forEach(button => {
            button.addEventListener('click', function () {
                const taskId = this.dataset.taskId;
                if (deleteForm) {
                    deleteForm.action = `/delete/${taskId}`;
                }
                const modal = new bootstrap.Modal(deleteModal);
                modal.show();
            });
        });
    }

    // ============================================
    // 5. SEARCH (Real-time with debounce)
    // ============================================
    const searchInput = document.getElementById('searchTasks');

    if (searchInput) {
        let searchTimeout;
        searchInput.addEventListener('input', function () {
            clearTimeout(searchTimeout);
            searchTimeout = setTimeout(() => {
                const url = new URL(window.location.href);
                url.searchParams.set('search', this.value);
                window.location.href = url.toString();
            }, 400);
        });
    }

    // ============================================
    // 6. FILTERS
    // ============================================
    const filterStatus   = document.getElementById('filterStatus');
    const filterPriority = document.getElementById('filterPriority');
    const filterCategory = document.getElementById('filterCategory');
    const sortTasks      = document.getElementById('sortTasks');

    function applyFilters() {
        const url = new URL(window.location.href);
        if (filterStatus)   url.searchParams.set('status',   filterStatus.value);
        if (filterPriority) url.searchParams.set('priority', filterPriority.value);
        if (filterCategory) url.searchParams.set('category', filterCategory.value);
        if (sortTasks)      url.searchParams.set('sort',     sortTasks.value);
        window.location.href = url.toString();
    }

    [filterStatus, filterPriority, filterCategory, sortTasks].forEach(el => {
        if (el) el.addEventListener('change', applyFilters);
    });

    // ============================================
    // 7. EXPORT TASKS
    // ============================================
    window.exportTasks = function () {
        window.location.href = '/export/csv';
    };

    // ============================================
    // 8. STATISTICS MODAL
    // ============================================
    const statsModal = document.getElementById('statsModal');
    if (statsModal) {
        statsModal.addEventListener('show.bs.modal', loadStatistics);
    }

    function loadStatistics() {
        fetch('/api/tasks')
            .then(response => response.json())
            .then(tasks => {
                const stats = calculateStats(tasks);
                const container = document.getElementById('statsContent');
                if (container) {
                    container.innerHTML = `
                        <div class="col-md-3 col-6">
                            <div class="stat-item text-center"><h6>Total</h6><h3>${stats.total}</h3></div>
                        </div>
                        <div class="col-md-3 col-6">
                            <div class="stat-item text-center"><h6>Completed</h6><h3>${stats.completed}</h3></div>
                        </div>
                        <div class="col-md-3 col-6">
                            <div class="stat-item text-center"><h6>Pending</h6><h3>${stats.pending}</h3></div>
                        </div>
                        <div class="col-md-3 col-6">
                            <div class="stat-item text-center"><h6>In Progress</h6><h3>${stats.inProgress}</h3></div>
                        </div>
                        <div class="col-md-4 col-6 mt-3">
                            <div class="stat-item text-center"><h6>High Priority</h6><h3>${stats.highPriority}</h3></div>
                        </div>
                        <div class="col-md-4 col-6 mt-3">
                            <div class="stat-item text-center"><h6>Medium Priority</h6><h3>${stats.mediumPriority}</h3></div>
                        </div>
                        <div class="col-md-4 col-6 mt-3">
                            <div class="stat-item text-center"><h6>Low Priority</h6><h3>${stats.lowPriority}</h3></div>
                        </div>
                    `;
                }
            })
            .catch(() => {
                const container = document.getElementById('statsContent');
                if (container) {
                    container.innerHTML = `<div class="col-12 text-center text-danger"><p>Failed to load statistics.</p></div>`;
                }
            });
    }

    function calculateStats(tasks) {
        const stats = { total: tasks.length, completed: 0, pending: 0, inProgress: 0, highPriority: 0, mediumPriority: 0, lowPriority: 0 };
        tasks.forEach(task => {
            if (task.status === 'Completed')  stats.completed++;
            else if (task.status === 'Pending') stats.pending++;
            else if (task.status === 'In Progress') stats.inProgress++;
            if (task.priority === 'High')   stats.highPriority++;
            else if (task.priority === 'Medium') stats.mediumPriority++;
            else if (task.priority === 'Low') stats.lowPriority++;
        });
        return stats;
    }

    // ============================================
    // FIX 6: NOTIFICATION BADGE — load real count
    // ============================================
    function updateOverdueBadge(count) {
        const badge = document.querySelector('.notification-badge .badge');
        if (!badge) return;
        badge.textContent = count;
        badge.style.display = count > 0 ? '' : 'none';
    }

    // Load real overdue count on page load
    fetch('/api/stats')
        .then(r => r.json())
        .then(stats => updateOverdueBadge(stats.overdue))
        .catch(() => {});

    // ============================================
    // 9. KEYBOARD SHORTCUTS
    // ============================================
    document.addEventListener('keydown', function (e) {
        if (e.ctrlKey && e.key === '/') {
            e.preventDefault();
            if (sidebarToggle) sidebarToggle.click();
        }
        if (e.key === 'Escape') {
            const openModal = document.querySelector('.modal.show');
            if (openModal) {
                const modal = bootstrap.Modal.getInstance(openModal);
                if (modal) modal.hide();
            }
        }
    });

    // ============================================
    // 10. AUTO-DISMISS FLASH MESSAGES
    // ============================================
    document.querySelectorAll('.alert').forEach(message => {
        setTimeout(() => {
            const closeBtn = message.querySelector('.btn-close');
            if (closeBtn) closeBtn.click();
        }, 5000);
    });

    // ============================================
    // 11. TOOLTIP INITIALIZATION
    // ============================================
    document.querySelectorAll('[data-bs-toggle="tooltip"]').forEach(el => {
        new bootstrap.Tooltip(el);
    });

    console.log('✅ Smart To-Do List Manager initialized successfully!');
});
