import { Routes } from '@angular/router';
import { authGuard } from './core/guards/auth.guard';

export const routes: Routes = [
  // Public routes
  {
    path: 'login',
    loadComponent: () => import('./features/auth/login/login.component').then((m) => m.LoginComponent)
  },
  {
    path: 'register',
    loadComponent: () => import('./features/auth/register/register.component').then((m) => m.RegisterComponent)
  },

  // Protected application routes
  {
    path: 'dashboard',
    canActivate: [authGuard],
    loadComponent: () => import('./features/dashboard/dashboard.component').then((m) => m.DashboardComponent)
  },
  {
    path: 'knowledge-bases',
    canActivate: [authGuard],
    loadComponent: () => import('./features/knowledge-bases/kb-list/kb-list.component').then((m) => m.KbListComponent)
  },
  {
    path: 'knowledge-bases/:id',
    canActivate: [authGuard],
    loadComponent: () => import('./features/knowledge-bases/kb-detail/kb-detail.component').then((m) => m.KbDetailComponent)
  },
  {
    path: 'documents',
    canActivate: [authGuard],
    loadComponent: () => import('./features/documents/document-list/document-list.component').then((m) => m.DocumentListComponent)
  },
  {
    path: 'chat',
    canActivate: [authGuard],
    loadComponent: () => import('./features/chat/chat-view/chat-view.component').then((m) => m.ChatViewComponent)
  },
  {
    path: 'playground',
    canActivate: [authGuard],
    loadComponent: () => import('./features/playground/retrieval-playground/retrieval-playground.component').then((m) => m.RetrievalPlaygroundComponent)
  },

  // Fallbacks
  {
    path: '',
    pathMatch: 'full',
    redirectTo: 'dashboard'
  },
  {
    path: '**',
    redirectTo: 'dashboard'
  }
];
