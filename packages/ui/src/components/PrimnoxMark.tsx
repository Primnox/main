/* The brand mark — two flag-like panels forming a "P", recreated as inline
 * SVG from the logo image itself (no source vector file was available).
 * Fixed brand colors, not theme tokens: a logo keeps its own identity
 * regardless of which Fluent theme/accent is active, the same way it would
 * on a light or dark background outside the app.
 */
export function PrimnoxMark({ size = 20 }: { size?: number }) {
  return (
    <svg width={size} height={size * 1.17} viewBox="0 0 48 56" fill="none" aria-hidden="true">
      <path
        d="M22 8 C22 6.3 20.6 5 18.9 5.4 L15.2 6.3 C13.8 6.6 12.8 7.9 12.8 9.3 L12.8 42.5 C12.8 44.6 15.3 45.7 16.8 44.2 L21.4 39.6 C21.8 39.2 22 38.7 22 38.1 Z"
        fill="#F1EFEA"
      />
      <path
        d="M26 3.6 C26 2.1 27.6 1.1 28.9 1.8 L34.3 4.6 C35.3 5.1 36 6.2 36 7.4 L36 24.6 C36 25.8 35.3 26.9 34.3 27.4 L28.9 30.2 C27.6 30.9 26 29.9 26 28.4 Z"
        fill="#8B93E0"
      />
    </svg>
  );
}
