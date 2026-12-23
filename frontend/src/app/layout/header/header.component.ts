import { Component, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterModule } from '@angular/router';
import { AuthService } from '../../core/services/auth.service';
import { Organization } from '../../core/models/auth.model';

@Component({
  selector: 'app-header',
  standalone: true,
  imports: [CommonModule, RouterModule],
  template: `
    <header class="app-header">
      <div class="brand">
        <div class="logo-icon">
          <span class="material-icons-round">hub</span>
        </div>
        <div class="brand-text">
          <span class="brand-title">EKIP</span>
          <span class="brand-sub">Enterprise Knowledge Platform</span>
        </div>
      </div>

      <div class="actions">
        <!-- Organization Switcher -->
        @if (authService.organizations().length > 0) {
          <div class="org-selector">
            <span class="material-icons-round org-icon">business</span>
            <select
              [value]="authService.activeOrg()?.org_id"
              (change)="onOrgChange($event)"
              class="org-select"
            >
              @for (org of authService.organizations(); track org.org_id) {
                <option [value]="org.org_id">{{ org.name }}</option>
              }
            </select>
          </div>
        }

        <!-- User Profile & Role -->
        @if (authService.currentUser(); as user) {
          <div class="user-pill">
            <div class="avatar">
              {{ user.display_name ? user.display_name.charAt(0) : 'U' }}
            </div>
            <div class="user-info">
              <span class="user-name">{{ user.display_name }}</span>
              <span class="user-role badge badge-info">{{ authService.userRole() }}</span>
            </div>
            <button class="logout-btn" (click)="authService.logout()" title="Logout">
              <span class="material-icons-round">logout</span>
            </button>
          </div>
        }
      </div>
    </header>
  `,
  styles: [`
    .app-header {
      height: 64px;
      background: var(--bg-surface);
      border-bottom: 1px solid var(--border-color);
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 0 24px;
      position: sticky;
      top: 0;
      z-index: 100;
    }

    .brand {
      display: flex;
      align-items: center;
      gap: 12px;

      .logo-icon {
        width: 36px;
        height: 36px;
        background: linear-gradient(135deg, #3b82f6, #8b5cf6);
        border-radius: 8px;
        display: flex;
        align-items: center;
        justify-content: center;
        color: white;

        span {
          font-size: 22px;
        }
      }

      .brand-text {
        display: flex;
        flex-direction: column;

        .brand-title {
          font-size: 1.15rem;
          font-weight: 700;
          letter-spacing: 0.05em;
          color: var(--text-primary);
        }

        .brand-sub {
          font-size: 0.72rem;
          color: var(--text-secondary);
        }
      }
    }

    .actions {
      display: flex;
      align-items: center;
      gap: 16px;
    }

    .org-selector {
      display: flex;
      align-items: center;
      gap: 8px;
      background: var(--bg-surface-elevated);
      border: 1px solid var(--border-color);
      border-radius: 8px;
      padding: 6px 12px;

      .org-icon {
        color: var(--text-secondary);
        font-size: 18px;
      }

      .org-select {
        background: transparent;
        border: none;
        color: var(--text-primary);
        font-size: 0.875rem;
        font-weight: 500;
        outline: none;
        cursor: pointer;

        option {
          background: var(--bg-surface-elevated);
          color: var(--text-primary);
        }
      }
    }

    .user-pill {
      display: flex;
      align-items: center;
      gap: 10px;
      background: var(--bg-surface-elevated);
      border: 1px solid var(--border-color);
      border-radius: 20px;
      padding: 4px 12px 4px 6px;

      .avatar {
        width: 30px;
        height: 30px;
        border-radius: 50%;
        background: var(--accent-primary);
        color: white;
        display: flex;
        align-items: center;
        justify-content: center;
        font-weight: 600;
        font-size: 0.85rem;
      }

      .user-info {
        display: flex;
        align-items: center;
        gap: 8px;

        .user-name {
          font-size: 0.875rem;
          font-weight: 500;
          color: var(--text-primary);
        }

        .user-role {
          font-size: 0.65rem;
          padding: 1px 6px;
        }
      }

      .logout-btn {
        background: transparent;
        border: none;
        color: var(--text-secondary);
        cursor: pointer;
        padding: 4px;
        display: flex;
        align-items: center;
        border-radius: 4px;

        &:hover {
          color: var(--accent-error);
        }
      }
    }
  `]
})
export class HeaderComponent {
  authService = inject(AuthService);

  onOrgChange(event: Event): void {
    const select = event.target as HTMLSelectElement;
    const orgId = select.value;
    const targetOrg = this.authService.organizations().find((o) => o.org_id === orgId);
    if (targetOrg) {
      this.authService.setActiveOrg(targetOrg);
      // Reload page or re-trigger active knowledge base views
      window.location.reload();
    }
  }
}
