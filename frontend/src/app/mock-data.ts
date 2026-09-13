/* Static data for the isolated rewrite build — no backend calls yet.
 * Shapes are deliberately close to what the real API already returns
 * (see lib/crs.ts) so wiring this up later is a data-source swap, not a
 * component rewrite.
 */

export interface MockConversation {
  id: string;
  title: string;
  updatedAt: number;
  pinned?: boolean;
  folderId?: string;
}

export const MOCK_FOLDERS = [
  { id: 'f1', name: 'DSA Exam' },
  { id: 'f2', name: 'Primnox Development' },
];

export const MOCK_CONVERSATIONS: MockConversation[] = [
  { id: 'c1', title: 'DSA Study Plan', updatedAt: Date.now() - 1000 * 60 * 20, pinned: true },
  { id: 'c2', title: 'Research: CUA', updatedAt: Date.now() - 1000 * 60 * 60 * 3 },
  { id: 'c3', title: 'Bike Trip Analysis', updatedAt: Date.now() - 1000 * 60 * 60 * 26 },
  { id: 'c4', title: 'System Design Prep', updatedAt: Date.now() - 1000 * 60 * 60 * 50 },
  { id: 'c5', title: 'Explain Aho-Corasick', updatedAt: Date.now() - 1000 * 60 * 60 * 24 * 3, folderId: 'f1' },
  { id: 'c6', title: 'KMP Algorithm walkthrough', updatedAt: Date.now() - 1000 * 60 * 60 * 24 * 4, folderId: 'f1' },
];

export const MOCK_PROJECTS = [
  { id: 'p1', name: 'DSA Exam', kind: 'Academic', conversations: 12, files: 48, updatedAt: '2h ago' },
  { id: 'p2', name: 'Primnox Development', kind: 'Work', conversations: 21, files: 132, updatedAt: '1d ago' },
  { id: 'p3', name: 'Research: CUA', kind: 'Personal', conversations: 8, files: 24, updatedAt: '3d ago' },
  { id: 'p4', name: 'Trip Planning', kind: 'Personal', conversations: 6, files: 18, updatedAt: '1w ago' },
];

export const MOCK_NOTES = [
  { id: 'n1', title: 'KMP Algorithm', preview: 'Key Concepts\nPattern matching, Prefix function, Time complexity O(n+m)', updatedAt: '10:34 AM', pinned: true },
  { id: 'n2', title: 'System Design Notes', preview: 'Load balancing, caching strategies, database sharding', updatedAt: 'Yesterday, 5:12 PM' },
  { id: 'n3', title: 'Primnox Ideas', preview: 'Feature backlog and rough architecture sketches', updatedAt: 'Sep 10, 2026' },
  { id: 'n4', title: 'Travel Plan', preview: 'Hampi trip — day by day itinerary', updatedAt: 'Sep 8, 2026' },
];

export const MOCK_EVENTS = [
  { id: 'e1', title: 'DSA Revision', day: 12, start: '7:00 PM', end: '9:00 PM', kind: 'work' as const },
  { id: 'e2', title: 'Gym', day: 12, start: '6:00 PM', end: '7:00 PM', kind: 'personal' as const },
  { id: 'e3', title: 'Project Meeting', day: 15, start: '10:00 AM', end: '11:00 AM', kind: 'work' as const },
  { id: 'e4', title: 'Dinner with Friends', day: 15, start: '9:00 PM', end: '10:00 PM', kind: 'personal' as const },
  { id: 'e5', title: 'Exam', day: 20, start: 'All day', end: '', kind: 'urgent' as const },
];

export type LibraryCategory = 'Documents' | 'Images' | 'Code' | 'Others';

export const MOCK_LIBRARY_FILES: {
  id: string;
  name: string;
  kind: string;
  category: LibraryCategory;
  size: string;
  updatedAt: string;
}[] = [
  { id: 'l1', name: 'CO-2_Session1_PWM.pdf', kind: 'PDF', category: 'Documents', size: '3.2 MB', updatedAt: 'Sep 10, 2026' },
  { id: 'l2', name: 'DSA_Notes.md', kind: 'Markdown', category: 'Documents', size: '12 KB', updatedAt: 'Sep 9, 2026' },
  { id: 'l3', name: 'project_proposal.docx', kind: 'Word', category: 'Documents', size: '1.4 MB', updatedAt: 'Sep 8, 2026' },
  { id: 'l4', name: 'bike_route.png', kind: 'Image', category: 'Images', size: '1.1 MB', updatedAt: 'Sep 7, 2026' },
  { id: 'l5', name: 'web_scraper.py', kind: 'Python', category: 'Code', size: '4 KB', updatedAt: 'Sep 6, 2026' },
  { id: 'l6', name: 'research_summary.pdf', kind: 'PDF', category: 'Documents', size: '2.6 MB', updatedAt: 'Sep 5, 2026' },
  { id: 'l7', name: 'api_response_times.csv', kind: 'Spreadsheet', category: 'Others', size: '1.1 MB', updatedAt: 'Sep 4, 2026' },
  { id: 'l8', name: 'Trip_Photos.zip', kind: 'Archive', category: 'Others', size: '84 MB', updatedAt: 'Sep 3, 2026' },
];

/* `icon` points at a vendored Icons8 logo in public/integrations/ — see the
 * README there for provenance and the attribution the free tier requires.
 */
export const MOCK_INTEGRATIONS = [
  { id: 'i1', name: 'Google Drive', icon: '/integrations/google-drive.png', connected: true },
  { id: 'i2', name: 'GitHub', icon: '/integrations/github.png', connected: false },
  { id: 'i3', name: 'Gmail', icon: '/integrations/gmail.png', connected: true },
  { id: 'i4', name: 'Google Calendar', icon: '/integrations/google-calendar.png', connected: true },
  { id: 'i5', name: 'Notion', icon: '/integrations/notion.png', connected: false },
  { id: 'i6', name: 'Slack', icon: '/integrations/slack.png', connected: false },
];

export const MOCK_MEMORIES = [
  { id: 'm1', text: 'You prefer detailed explanations with examples when learning concepts.', addedAt: 'Sep 12, 2026' },
  { id: 'm2', text: "You're currently preparing for your DSA exam.", addedAt: 'Sep 10, 2026' },
  { id: 'm3', text: "You're interested in building Primnox.", addedAt: 'Sep 8, 2026' },
  { id: 'm4', text: 'You prefer concise answers for simple questions.', addedAt: 'Sep 5, 2026' },
];
