import { Routes } from '@angular/router';
import { ShellComponent } from './layout/shell/shell.component';

export const routes: Routes = [
  {
    path: '',
    component: ShellComponent,
    children: [
      {
        path: '',
        title: 'Dashboard | BuddhiAI CLI',
        loadComponent: () =>
          import('./features/dashboard/dashboard.component').then((m) => m.DashboardComponent),
      },
      {
        path: 'explorer',
        title: 'Explorer | BuddhiAI CLI',
        loadComponent: () =>
          import('./features/explorer/explorer.component').then((m) => m.ExplorerComponent),
      },
      {
        path: 'tasks',
        title: 'Task Trace | BuddhiAI CLI',
        loadComponent: () =>
          import('./features/tasks/task-trace.component').then((m) => m.TaskTraceComponent),
      },
    ],
  },
  {
    path: '**',
    redirectTo: '',
  },
];
