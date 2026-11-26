import { Component, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router, RouterModule } from '@angular/router';
import { AuthService } from '../../../core/services/auth.service';

@Component({
  selector: 'app-login',
  standalone: true,
  imports: [CommonModule, ReactiveFormsModule, RouterModule],
  template: `
    <div class="auth-container">
      <div class="auth-card">
        <div class="auth-header">
          <div class="logo">
            <span class="material-icons-round">hub</span>
          </div>
          <h2>Sign in to EKIP</h2>
          <p>Enterprise Knowledge Intelligence Platform</p>
        </div>

        @if (errorMessage()) {
          <div class="error-banner">
            <span class="material-icons-round">error</span>
            <span>{{ errorMessage() }}</span>
          </div>
        }

        <form [formGroup]="loginForm" (ngSubmit)="onSubmit()" class="auth-form">
          <div class="form-group">
            <label for="email">Work Email</label>
            <input
              id="email"
              type="email"
              formControlName="email"
              placeholder="alex@enterprise.com"
              class="form-control"
            />
          </div>

          <div class="form-group">
            <label for="password">Password</label>
            <input
              id="password"
              type="password"
              formControlName="password"
              placeholder="••••••••••••"
              class="form-control"
            />
          </div>

          <button
            type="submit"
            [disabled]="loginForm.invalid || isLoading()"
            class="submit-btn"
          >
            @if (isLoading()) {
              <span class="spinner"></span> Signing in...
            } @else {
              Sign In
            }
          </button>
        </form>

        <div class="demo-fill">
          <span class="demo-label">Testing tip:</span>
          <button type="button" class="demo-btn" (click)="fillDemoCredentials()">
            Auto-fill demo credentials
          </button>
        </div>

        <div class="auth-footer">
          <span>Need an enterprise tenant?</span>
          <a routerLink="/register">Register organization</a>
        </div>
      </div>
    </div>
  `,
  styles: [`
    .auth-container {
      min-height: 100vh;
      display: flex;
      align-items: center;
      justify-content: center;
      background: radial-gradient(circle at 50% 20%, #1e293b 0%, #0b0f19 70%);
      padding: 24px;
    }

    .auth-card {
      width: 100%;
      max-width: 440px;
      background: var(--bg-surface);
      border: 1px solid var(--border-color);
      border-radius: 12px;
      padding: 36px 32px;
      box-shadow: 0 12px 32px rgba(0, 0, 0, 0.4);
    }

    .auth-header {
      text-align: center;
      margin-bottom: 28px;

      .logo {
        width: 48px;
        height: 48px;
        background: linear-gradient(135deg, #3b82f6, #8b5cf6);
        border-radius: 12px;
        display: flex;
        align-items: center;
        justify-content: center;
        color: white;
        margin: 0 auto 16px;

        span {
          font-size: 28px;
        }
      }

      h2 {
        margin: 0 0 6px;
        font-size: 1.5rem;
        font-weight: 700;
        color: var(--text-primary);
      }

      p {
        margin: 0;
        font-size: 0.875rem;
        color: var(--text-secondary);
      }
    }

    .error-banner {
      display: flex;
      align-items: center;
      gap: 10px;
      padding: 12px 14px;
      background: rgba(239, 68, 68, 0.15);
      border: 1px solid rgba(239, 68, 68, 0.3);
      border-radius: 8px;
      color: #f87171;
      font-size: 0.85rem;
      margin-bottom: 20px;

      span:first-child {
        font-size: 18px;
      }
    }

    .auth-form {
      display: flex;
      flex-direction: column;
      gap: 18px;
    }

    .form-group {
      display: flex;
      flex-direction: column;
      gap: 6px;

      label {
        font-size: 0.85rem;
        font-weight: 500;
        color: var(--text-secondary);
      }

      .form-control {
        background: var(--bg-surface-elevated);
        border: 1px solid var(--border-color);
        border-radius: 8px;
        padding: 12px 14px;
        color: var(--text-primary);
        font-size: 0.95rem;
        outline: none;
        transition: border-color 0.15s ease;

        &:focus {
          border-color: var(--accent-primary);
          box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.2);
        }
      }
    }

    .submit-btn {
      margin-top: 8px;
      padding: 12px;
      background: var(--accent-primary);
      color: white;
      border: none;
      border-radius: 8px;
      font-size: 0.95rem;
      font-weight: 600;
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 8px;
      transition: background 0.15s ease;

      &:hover:not(:disabled) {
        background: var(--accent-primary-hover);
      }

      &:disabled {
        opacity: 0.6;
        cursor: not-allowed;
      }
    }

    .demo-fill {
      margin-top: 20px;
      padding-top: 16px;
      border-top: 1px dashed var(--border-color);
      display: flex;
      align-items: center;
      justify-content: space-between;

      .demo-label {
        font-size: 0.75rem;
        color: var(--text-muted);
      }

      .demo-btn {
        background: transparent;
        border: 1px solid var(--border-color);
        color: var(--accent-primary);
        padding: 4px 10px;
        border-radius: 6px;
        font-size: 0.75rem;
        cursor: pointer;

        &:hover {
          background: var(--bg-surface-elevated);
        }
      }
    }

    .auth-footer {
      margin-top: 24px;
      text-align: center;
      font-size: 0.85rem;
      color: var(--text-secondary);

      a {
        color: var(--accent-primary);
        text-decoration: none;
        margin-left: 6px;
        font-weight: 500;

        &:hover {
          text-decoration: underline;
        }
      }
    }

    .spinner {
      width: 16px;
      height: 16px;
      border: 2px solid rgba(255, 255, 255, 0.3);
      border-top-color: white;
      border-radius: 50%;
      animation: spin 0.8s linear infinite;
    }

    @keyframes spin {
      to { transform: rotate(360deg); }
    }
  `]
})
export class LoginComponent {
  private fb = inject(FormBuilder);
  private authService = inject(AuthService);
  private router = inject(Router);

  isLoading = signal(false);
  errorMessage = signal<string | null>(null);

  loginForm = this.fb.group({
    email: ['', [Validators.required, Validators.email]],
    password: ['', [Validators.required, Validators.minLength(8)]]
  });

  fillDemoCredentials(): void {
    this.loginForm.patchValue({
      email: 'admin@ekip.ai',
      password: 'EnterprisePassword123!'
    });
  }

  onSubmit(): void {
    if (this.loginForm.invalid) return;

    this.isLoading.set(true);
    this.errorMessage.set(null);

    const { email, password } = this.loginForm.value;
    this.authService.login({ email: email!, password: password! }).subscribe({
      next: () => {
        this.isLoading.set(false);
        this.router.navigate(['/dashboard']);
      },
      error: (err) => {
        this.isLoading.set(false);
        this.errorMessage.set(err.error?.error?.message || 'Invalid email or password.');
      }
    });
  }
}
