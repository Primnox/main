import { makeStyles, tokens } from '@fluentui/react-components';

/* One frame for every page that is not a chat: Projects, Library, Memory,
 * Tasks, Calendar, Notes. Each used to set its own padding, width and header,
 * so a title sat at a different height on every page, one list ran the full
 * width of a 1440px window while the next stopped at 880px, and a header row
 * holding a button was taller than one holding text. Switching pages made the
 * whole screen shift; that was most of what felt off.
 *
 * The rule: the page scrolls; inside it, one centred column of a set width;
 * a header row of a fixed height, so a title lands at the same spot whether
 * the row also holds buttons or not; then a one-line intro. A side panel
 * (Tasks' reminders, Calendar's day) is a column of its own beside it, on the
 * side-panel surface, with a smaller title on the same header line.
 */
export const usePageFrame = makeStyles({
  /* A whole-view page: it scrolls (scrollbar at the window's edge), and its
     content is centred at the column width by its side padding. */
  page: {
    height: '100%',
    overflowY: 'auto',
    boxSizing: 'border-box',
    paddingTop: tokens.spacingVerticalXXL,
    paddingBottom: tokens.spacingVerticalXXXL,
    paddingLeft: 'max(32px, calc((100% - 976px) / 2))',
    paddingRight: 'max(32px, calc((100% - 976px) / 2))',
    '@media (max-width: 720px)': { paddingLeft: tokens.spacingHorizontalL, paddingRight: tokens.spacingHorizontalL },
  },
  /* A page beside a side panel: the row holding both, the page's scroller,
     and a centred column in it. In a narrow window the panel goes under the
     page instead of squeezing it to a strip, and the two scroll as one. */
  split: {
    display: 'flex',
    height: '100%',
    minHeight: 0,
    '@media (max-width: 760px)': { flexDirection: 'column', overflowY: 'auto' },
  },
  scroller: {
    flex: 1,
    minWidth: 0,
    height: '100%',
    overflowY: 'auto',
    boxSizing: 'border-box',
    '@media (max-width: 760px)': { flex: 'none', height: 'auto', overflowY: 'visible' },
  },
  column: {
    boxSizing: 'border-box',
    width: '100%',
    maxWidth: '1040px',
    marginLeft: 'auto',
    marginRight: 'auto',
    padding: `${tokens.spacingVerticalXXL} ${tokens.spacingHorizontalXXXL} ${tokens.spacingVerticalXXXL}`,
    '@media (max-width: 720px)': { padding: `${tokens.spacingVerticalL} ${tokens.spacingHorizontalL}` },
  },
  /* For a page of rows rather than a grid of cards. */
  narrowPage: {
    paddingLeft: 'max(32px, calc((100% - 816px) / 2))',
    paddingRight: 'max(32px, calc((100% - 816px) / 2))',
  },
  narrowColumn: { maxWidth: '880px' },
  header: {
    display: 'flex',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: tokens.spacingHorizontalS,
    minHeight: '40px',
    marginBottom: tokens.spacingVerticalXS,
  },
  title: {
    margin: 0,
    fontSize: tokens.fontSizeBase600,
    lineHeight: tokens.lineHeightBase600,
    fontWeight: tokens.fontWeightSemibold,
    color: tokens.colorNeutralForeground1,
  },
  meta: { color: tokens.colorNeutralForeground3 },
  spacer: { flex: 1 },
  intro: {
    display: 'block',
    maxWidth: '72ch',
    color: tokens.colorNeutralForeground3,
    fontSize: tokens.fontSizeBase300,
    lineHeight: tokens.lineHeightBase300,
    marginBottom: tokens.spacingVerticalXL,
  },
  side: {
    width: '300px',
    flex: 'none',
    boxSizing: 'border-box',
    height: '100%',
    overflowY: 'auto',
    padding: `${tokens.spacingVerticalXXL} ${tokens.spacingHorizontalL}`,
    borderLeft: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground2,
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalS,
    '@media (max-width: 760px)': {
      width: '100%',
      height: 'auto',
      overflowY: 'visible',
      borderLeft: 'none',
      borderTop: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    },
  },
  sideHeader: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalXS,
    minHeight: '40px',
  },
  sideTitle: {
    flex: 1,
    minWidth: 0,
    margin: 0,
    fontSize: tokens.fontSizeBase400,
    lineHeight: tokens.lineHeightBase400,
    fontWeight: tokens.fontWeightSemibold,
    color: tokens.colorNeutralForeground1,
  },
  /* An empty page: a short line under the header, where the content would
     start, rather than text floating in the middle of the screen. */
  empty: {
    padding: `${tokens.spacingVerticalXXL} ${tokens.spacingHorizontalXL}`,
    borderRadius: tokens.borderRadiusLarge,
    border: `${tokens.strokeWidthThin} dashed ${tokens.colorNeutralStroke2}`,
    color: tokens.colorNeutralForeground3,
  },
});
