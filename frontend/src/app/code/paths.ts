/** The folder with your home as ~: "C:\Users\anike\AppData\Local\Temp\…" was cut
 *  before it reached the part that tells folders apart. The full path stays in its tooltip. */
export const homeShort = (folder: string) => folder.replace(/^(?:[A-Za-z]:[\\/]Users[\\/][^\\/]+|\/(?:home|Users)\/[^/]+)(?=[\\/]|$)/, '~');
