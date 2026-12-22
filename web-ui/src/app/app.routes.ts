import { Routes } from '@angular/router';
import { PlaceholderPageComponent } from './features/placeholder-page.component';

export const routes: Routes = [
  { path: '', redirectTo: 'chat', pathMatch: 'full' },
  { path: 'chat', title: 'Chat | Buddhi', component: PlaceholderPageComponent, data: { title: 'Chat Workspace', summary: 'Streaming local LiteRT-LM conversations with @file context and inspector.' } },
  { path: 'history', title: 'History | Buddhi', component: PlaceholderPageComponent, data: { title: 'History', summary: 'Searchable SQLite thread and turn archive.' } },
  { path: 'models', title: 'Models | Buddhi', component: PlaceholderPageComponent, data: { title: 'Local Models (LiteRT-LM)', summary: 'Manage Gemma 4 E4B/E2B weights, GPU/CPU backend, and speculative decoding.' } },
  { path: 'customizations', title: 'Customizations | Buddhi', component: PlaceholderPageComponent, data: { title: 'Customizations (.agents/)', summary: 'Skills, rules, digest-gated hooks, subagent presets, plugins, and stdio MCP servers.' } },
  { path: 'goals', title: 'Goals | Buddhi', component: PlaceholderPageComponent, data: { title: 'Autonomous /goal Runner', summary: 'Verification-gated goal loop timeline, check confirmation, and stall/rejection guards.' } },
  { path: 'workflows', title: 'Workflows | Buddhi', component: PlaceholderPageComponent, data: { title: 'Paper2Code Workflows', summary: 'Multi-stage spec/paper-to-code orchestration on the local runtime.' } },
  { path: 'automations', title: 'Automations | Buddhi', component: PlaceholderPageComponent, data: { title: 'Scheduled Automations', summary: 'Cron and interval local agent jobs with SQLite run history.' } },
  { path: 'approvals', title: 'Approvals | Buddhi', component: PlaceholderPageComponent, data: { title: 'Approvals', summary: 'Pending and resolved human-in-the-loop tool permission decisions.' } },
  { path: 'usage', title: 'Usage | Buddhi', component: PlaceholderPageComponent, data: { title: 'Usage', summary: 'Local token budget and context-pressure metrics.' } },
  { path: 'settings', title: 'Settings | Buddhi', component: PlaceholderPageComponent, data: { title: 'Settings', summary: 'Workspace and ~/.buddhi preferences, theme mode, and approval policies.' } },
  { path: 'system-info', title: 'System Info | Buddhi', component: PlaceholderPageComponent, data: { title: 'System Info', summary: 'Daemon health, LiteRT-LM status, and desktop sidecar recovery.' } },
  { path: '**', redirectTo: 'chat' },
];
