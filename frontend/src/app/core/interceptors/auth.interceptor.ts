import { HttpInterceptorFn } from '@angular/common/http';
import { inject } from '@angular/core';
import { AuthService } from '../services/auth.service';

export const authInterceptor: HttpInterceptorFn = (req, next) => {
  const authService = inject(AuthService);
  const token = authService.getAccessToken();
  const orgId = authService.getActiveOrgId();

  let headers = req.headers;

  if (token) {
    headers = headers.set('Authorization', `Bearer ${token}`);
  }

  if (orgId && !headers.has('X-Organization-ID')) {
    headers = headers.set('X-Organization-ID', orgId);
  }

  const clonedReq = req.clone({ headers });
  return next(clonedReq);
};
