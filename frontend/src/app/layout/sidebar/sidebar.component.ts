import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterModule } from '@angular/router';

interface NavItem {
  label: string;
  route: string;
  icon: string;
}

@Component({
  selector: 'app-sidebar',
  standalone: true,
  imports: [CommonModule, RouterModule],
  template: `
    <aside class="app-sidebar">
      <nav class="nav-menu">
        @for (item of navItems; track item.route) {
          <a
            [routerLink]="item.route"
            routerLinkActive="active"
            class="nav-link"
          >
            <span class="material-icons-round nav-icon">{{ item.icon }}</span>
            <span class="nav-label">{{ item.label }}</span>
          </a>
        }
      </nav>

      <div class="sidebar-footer">
        <div class="engine-badge">
          <span class="material-icons-round badge-icon">bolt</span>
          <div class="badge-content">
            <span class="badge-title">Gemini 2.0 & Qdrant</span>
            <span class="badge-desc">Hybrid RRF Powered</span>
          </div>
        </div>
      </div>
    </aside>
  `,
  styles: [`
    .app-sidebar {
      width: 250px;
      background: var(--bg-surface);
      border-right: 1px solid var(--border-color);
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      padding: 24px 16px;
      height: calc(100vh - 64px);
    }

    .nav-menu {
      display: flex;
      flex-direction: column;
      gap: 6px;
    }

    .nav-link {
      display: flex;
      align-items: center;
      gap: 12px;
      padding: 10px 14px;
      border-radius: 8px;
      color: var(--text-secondary);
      text-decoration: none;
      font-size: 0.9rem;
      font-weight: 500;
      transition: all 0.15s ease;

      .nav-icon {
        font-size: 20px;
        color: var(--text-muted);
        transition: color 0.15s ease;
      }

      &:hover {
        background: var(--bg-surface-elevated);
        color: var(--text-primary);

        .nav-icon {
          color: var(--text-primary);
        }
      }

      &.active {
        background: rgba(59, 130, 246, 0.15);
        color: var(--accent-primary);
        border: 1px solid rgba(59, 130, 246, 0.3);

        .nav-icon {
          color: var(--accent-primary);
        }
      }
    }

    .sidebar-footer {
      padding-top: 16px;
      border-top: 1px solid var(--border-color);

      .engine-badge {
        display: flex;
        align-items: center;
        gap: 10px;
        padding: 10px 12px;
        background: var(--bg-surface-elevated);
        border: 1px solid var(--border-color);
        border-radius: 8px;

        .badge-icon {
          color: var(--accent-warning);
          font-size: 22px;
        }

        .badge-content {
          display: flex;
          flex-direction: column;

          .badge-title {
            font-size: 0.8rem;
            font-weight: 600;
            color: var(--text-primary);
          }

          .badge-desc {
            font-size: 0.7rem;
            color: var(--text-secondary);
          }
        }
      }
    }
  `]
})
export class SidebarComponent {
  navItems: NavItem[] = [
    { label: 'Dashboard', route: '/dashboard', icon: 'dashboard' },
    { label: 'Knowledge Bases', route: '/knowledge-bases', icon: 'auto_stories' },
    { label: 'Documents', route: '/documents', icon: 'description' },
    { label: 'RAG Chat', route: '/chat', icon: 'smart_toy' },
    { label: 'Retrieval Playground', route: '/playground', icon: 'travel_explore' }
  ];
}
