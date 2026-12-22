import { Routes } from '@angular/router';

export const routes: Routes = [
  { path: '', redirectTo: 'chat', pathMatch: 'full' },
  {
    path: 'chat',
    title: 'Chat | Buddhi',
    loadComponent: () =>
      import('./features/chat/chat-page.component').then((m) => m.ChatPageComponent),
  },
  {
    path: 'history',
    title: 'History | Buddhi',
    loadComponent: () =>
      import('./features/history/history-page.component').then((m) => m.HistoryPageComponent),
  },
  {
    path: 'models',
    title: 'Models | Buddhi',
    loadComponent: () =>
      import('./features/models/models-page.component').then((m) => m.ModelsPageComponent),
  },
  {
    path: 'customizations',
    title: 'Customizations | Buddhi',
    loadComponent: () =>
      import('./features/customizations/customizations-page.component').then(
        (m) => m.CustomizationsPageComponent,
      ),
  },
  {
    path: 'goals',
    title: 'Goals | Buddhi',
    loadComponent: () =>
      import('./features/goals/goals-page.component').then((m) => m.GoalsPageComponent),
  },
  {
    path: 'workflows',
    title: 'Workflows | Buddhi',
    loadComponent: () =>
      import('./features/workflows/workflows-page.component').then(
        (m) => m.WorkflowsPageComponent,
      ),
  },
  {
    path: 'automations',
    title: 'Automations | Buddhi',
    loadComponent: () =>
      import('./features/automations/automations-page.component').then(
        (m) => m.AutomationsPageComponent,
      ),
  },
  {
    path: 'approvals',
    title: 'Approvals | Buddhi',
    loadComponent: () =>
      import('./features/approvals/approvals-page.component').then(
        (m) => m.ApprovalsPageComponent,
      ),
  },
  {
    path: 'usage',
    title: 'Usage | Buddhi',
    loadComponent: () =>
      import('./features/usage/usage-page.component').then((m) => m.UsagePageComponent),
  },
  {
    path: 'settings',
    title: 'Settings | Buddhi',
    loadComponent: () =>
      import('./features/settings/settings-page.component').then((m) => m.SettingsPageComponent),
  },
  {
    path: 'system-info',
    title: 'System Info | Buddhi',
    loadComponent: () =>
      import('./features/system-info/system-info-page.component').then(
        (m) => m.SystemInfoPageComponent,
      ),
  },
  { path: '**', redirectTo: 'chat' },
];
