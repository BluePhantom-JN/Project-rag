import { Injectable, computed, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Router } from '@angular/router';
import { Observable, tap, catchError, of, map, switchMap } from 'rxjs';
import {
  LoginRequest,
  RegisterRequest,
  TokenResponse,
  User,
  Organization,
  UserRole
} from '../models/auth.model';
import { ApiResponse } from '../models/api-response.model';

@Injectable({
  providedIn: 'root'
})
export class AuthService {
  private http = inject(HttpClient);
  private router = inject(Router);

  private readonly ACCESS_TOKEN_KEY = 'ekip_access_token';
  private readonly REFRESH_TOKEN_KEY = 'ekip_refresh_token';
  private readonly ACTIVE_ORG_KEY = 'ekip_active_org_id';

  // Reactive State using Angular Signals
  currentUser = signal<User | null>(null);
  activeOrg = signal<Organization | null>(null);
  organizations = signal<Organization[]>([]);
  isLoading = signal<boolean>(false);

  isAuthenticated = computed(() => !!this.currentUser());
  userRole = computed<UserRole>(() => this.activeOrg()?.role || 'viewer');

  constructor() {
    this.initAuth();
  }

  private initAuth(): void {
    const token = this.getAccessToken();
    if (token) {
      this.loadProfile().subscribe({
        error: () => this.clearSession()
      });
    }
  }

  getAccessToken(): string | null {
    return localStorage.getItem(this.ACCESS_TOKEN_KEY);
  }

  getRefreshToken(): string | null {
    return localStorage.getItem(this.REFRESH_TOKEN_KEY);
  }

  getActiveOrgId(): string | null {
    return this.activeOrg()?.org_id || localStorage.getItem(this.ACTIVE_ORG_KEY);
  }

  login(credentials: LoginRequest): Observable<User> {
    this.isLoading.set(true);
    return this.http.post<ApiResponse<TokenResponse>>('/api/v1/auth/login', credentials).pipe(
      tap((res) => {
        localStorage.setItem(this.ACCESS_TOKEN_KEY, res.data.access_token);
        localStorage.setItem(this.REFRESH_TOKEN_KEY, res.data.refresh_token);
      }),
      switchMap(() => this.loadProfile()),
      tap(() => this.isLoading.set(false)),
      catchError((err) => {
        this.isLoading.set(false);
        throw err;
      })
    );
  }

  register(payload: RegisterRequest): Observable<User> {
    this.isLoading.set(true);
    return this.http.post<ApiResponse<User>>('/api/v1/auth/register', payload).pipe(
      switchMap(() => this.login({ email: payload.email, password: payload.password })),
      tap(() => this.isLoading.set(false)),
      catchError((err) => {
        this.isLoading.set(false);
        throw err;
      })
    );
  }

  loadProfile(): Observable<User> {
    return this.http.get<ApiResponse<User>>('/api/v1/auth/me').pipe(
      tap((res) => this.currentUser.set(res.data)),
      switchMap((res) => this.loadOrganizations().pipe(map(() => res.data)))
    );
  }

  loadOrganizations(): Observable<Organization[]> {
    return this.http.get<ApiResponse<Organization[]>>('/api/v1/organizations').pipe(
      // API returns `id`; the UI uses `org_id` (sent as X-Organization-ID)
      map((res) => (res.data || []).map((o: any) => ({ ...o, org_id: o.org_id ?? o.id }) as Organization)),
      tap((orgs) => {
        this.organizations.set(orgs);
        const savedOrgId = localStorage.getItem(this.ACTIVE_ORG_KEY);
        const match = orgs.find((o) => o.org_id === savedOrgId);
        if (match) {
          this.activeOrg.set(match);
        } else if (orgs.length > 0) {
          this.setActiveOrg(orgs[0]);
        }
      })
    );
  }

  setActiveOrg(org: Organization): void {
    this.activeOrg.set(org);
    localStorage.setItem(this.ACTIVE_ORG_KEY, org.org_id);
  }

  refreshToken(): Observable<TokenResponse | null> {
    const refreshToken = this.getRefreshToken();
    if (!refreshToken) {
      this.clearSession();
      return of(null);
    }
    return this.http.post<ApiResponse<TokenResponse>>('/api/v1/auth/refresh', { refresh_token: refreshToken }).pipe(
      map((res) => res.data),
      tap((tokens) => {
        localStorage.setItem(this.ACCESS_TOKEN_KEY, tokens.access_token);
        localStorage.setItem(this.REFRESH_TOKEN_KEY, tokens.refresh_token);
      }),
      catchError(() => {
        this.clearSession();
        return of(null);
      })
    );
  }

  logout(): void {
    const refreshToken = this.getRefreshToken();
    if (refreshToken) {
      this.http.post('/api/v1/auth/logout', { refresh_token: refreshToken }).subscribe({
        next: () => {},
        error: () => {}
      });
    }
    this.clearSession();
    this.router.navigate(['/login']);
  }

  private clearSession(): void {
    localStorage.removeItem(this.ACCESS_TOKEN_KEY);
    localStorage.removeItem(this.REFRESH_TOKEN_KEY);
    localStorage.removeItem(this.ACTIVE_ORG_KEY);
    this.currentUser.set(null);
    this.activeOrg.set(null);
    this.organizations.set([]);
  }
}
