import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { provideRouter } from '@angular/router';
import { Component } from '@angular/core';
import { AuthService } from './auth.service';

@Component({ template: '' })
class DummyLoginComponent {}

describe('AuthService', () => {
  let service: AuthService;
  let httpTesting: HttpTestingController;

  beforeEach(() => {
    localStorage.clear();
    TestBed.configureTestingModule({
      providers: [
        AuthService,
        provideHttpClient(),
        provideHttpClientTesting(),
        provideRouter([
          { path: 'login', component: DummyLoginComponent }
        ])
      ]
    });
    service = TestBed.inject(AuthService);
    httpTesting = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpTesting.verify();
    localStorage.clear();
  });

  it('should be created and initial state unauthenticated', () => {
    expect(service).toBeTruthy();
    expect(service.isAuthenticated()).toBe(false);
    expect(service.currentUser()).toBeNull();
    expect(service.activeOrg()).toBeNull();
  });

  it('should store tokens on login and load profile', () => {
    const mockTokens = {
      access_token: 'fake-access-token',
      refresh_token: 'fake-refresh-token',
      token_type: 'bearer',
      expires_in: 3600
    };

    const mockUser = {
      user_id: 'user-123',
      email: 'test@enterprise.com',
      full_name: 'Test User',
      is_active: true,
      is_verified: true,
      created_at: new Date().toISOString()
    };

    const mockOrgs = [
      {
        org_id: 'org-123',
        name: 'Enterprise Org',
        slug: 'enterprise-org',
        role: 'org_admin' as const,
        is_active: true,
        created_at: new Date().toISOString()
      }
    ];

    service.login({ email: 'test@enterprise.com', password: 'password123' }).subscribe((user) => {
      expect(user.user_id).toBe('user-123');
      expect(service.isAuthenticated()).toBe(true);
      expect(service.getAccessToken()).toBe('fake-access-token');
      expect(service.activeOrg()?.org_id).toBe('org-123');
    });

    const loginReq = httpTesting.expectOne('/api/v1/auth/login');
    expect(loginReq.request.method).toBe('POST');
    loginReq.flush({ success: true, data: mockTokens });

    const meReq = httpTesting.expectOne('/api/v1/auth/me');
    expect(meReq.request.method).toBe('GET');
    meReq.flush({ success: true, data: mockUser });

    const orgsReq = httpTesting.expectOne('/api/v1/organizations');
    expect(orgsReq.request.method).toBe('GET');
    orgsReq.flush({ success: true, data: mockOrgs });
  });

  it('should clear tokens and reset signals on logout', () => {
    localStorage.setItem('ekip_access_token', 'test-token');
    localStorage.setItem('ekip_refresh_token', 'test-refresh');

    service.logout();

    const logoutReq = httpTesting.expectOne('/api/v1/auth/logout');
    expect(logoutReq.request.method).toBe('POST');
    logoutReq.flush({ success: true, data: { logged_out: true } });

    expect(service.getAccessToken()).toBeNull();
    expect(service.getRefreshToken()).toBeNull();
    expect(service.currentUser()).toBeNull();
    expect(service.activeOrg()).toBeNull();
    expect(service.isAuthenticated()).toBe(false);
  });
});
