import { Routes } from '@angular/router';

export const routes: Routes = [
  { path: '', redirectTo: 'chat', pathMatch: 'full' },
  {
    path: 'chat',
    title: 'Chat | BuddhiAI CLI',
    loadComponent: () =>
      import('./features/chat/chat-page.component').then((m) => m.ChatPageComponent),
  },
  {
    path: 'chat/:id',
    title: 'Chat | BuddhiAI CLI',
    loadComponent: () =>
      import('./features/chat/chat-page.component').then((m) => m.ChatPageComponent),
  },
  {
    path: 'history',
    title: 'History | BuddhiAI CLI',
    loadComponent: () =>
      import('./features/history/history-page.component').then((m) => m.HistoryPageComponent),
  },
  {
    path: 'models',
    title: 'Models | BuddhiAI CLI',
    loadComponent: () =>
      import('./features/models/models-page.component').then((m) => m.ModelsPageComponent),
  },
  {
    path: 'customizations',
    title: 'Customizations | BuddhiAI CLI',
    loadComponent: () =>
      import('./features/customizations/customizations-page.component').then(
        (m) => m.CustomizationsPageComponent,
      ),
  },
  {
    path: 'goals',
    title: 'Goals | BuddhiAI CLI',
    loadComponent: () =>
      import('./features/goals/goals-page.component').then((m) => m.GoalsPageComponent),
  },
  {
    path: 'workflows',
    title: 'Workflows | BuddhiAI CLI',
    loadComponent: () =>
      import('./features/workflows/workflows-page.component').then(
        (m) => m.WorkflowsPageComponent,
      ),
  },
  {
    path: 'automations',
    title: 'Automations | BuddhiAI CLI',
    loadComponent: () =>
      import('./features/automations/automations-page.component').then(
        (m) => m.AutomationsPageComponent,
      ),
  },
  {
    path: 'approvals',
    title: 'Approvals | BuddhiAI CLI',
    loadComponent: () =>
      import('./features/approvals/approvals-page.component').then(
        (m) => m.ApprovalsPageComponent,
      ),
  },
  {
    path: 'usage',
    title: 'Usage | BuddhiAI CLI',
    loadComponent: () =>
      import('./features/usage/usage-page.component').then((m) => m.UsagePageComponent),
  },
  {
    path: 'settings',
    title: 'Settings | BuddhiAI CLI',
    loadComponent: () =>
      import('./features/settings/settings-page.component').then((m) => m.SettingsPageComponent),
  },
  {
    path: 'system-info',
    title: 'System Info | BuddhiAI CLI',
    loadComponent: () =>
      import('./features/system-info/system-info-page.component').then(
        (m) => m.SystemInfoPageComponent,
      ),
  },
  { path: '**', redirectTo: 'chat' },
];
