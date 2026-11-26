import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { AuthService } from '../services/auth.service';
import { UserRole } from '../models/auth.model';

const ROLE_HIERARCHY: Record<UserRole, number> = {
  super_admin: 5,
  org_admin: 4,
  kb_admin: 3,
  editor: 2,
  viewer: 1
};

export const roleGuard = (minRole: UserRole): CanActivateFn => {
  return () => {
    const authService = inject(AuthService);
    const router = inject(Router);

    const userRole = authService.userRole();
    const userLevel = ROLE_HIERARCHY[userRole] || 0;
    const requiredLevel = ROLE_HIERARCHY[minRole] || 1;

    if (userLevel >= requiredLevel) {
      return true;
    }

    router.navigate(['/dashboard']);
    return false;
  };
};
