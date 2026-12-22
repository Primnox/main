const KINDS: [RegExp, string][] = [
  [/^(FIRST|LAST|MIDDLE|USER|ACCOUNT)NAME$/, 'A name'],
  [/^EMAIL$/, 'An email address'],
  [/^PHONE/, 'A phone number'],
  [/^(CITY|STATE|COUNTY|STREET|ZIPCODE|BUILDINGNUMBER|SECONDARYADDRESS|NEARBYGPSCOORDINATE)$/, 'A place'],
  [/^(CREDITCARD|IBAN|BIC|ACCOUNTNUMBER|MASKEDNUMBER|AMOUNT|BITCOIN|ETHEREUM|LITECOIN)/, 'A money detail'],
  [/^(PASSWORD|PIN|API_KEY|SECRET|TOKEN)/, 'A secret'],
  [/^(DATE|DOB|AGE)$/, 'A date or an age'],
  [/^(IP|IPV4|IPV6|MAC|URL|USERAGENT)$/, 'A web or network address'],
  [/^(COMPANYNAME|JOB)/, 'A detail about work'],
];
/** What a hidden detail was, in words: the Mirror's own label is "CITY" or "NEARBYGPSCOORDINATE". */
export const hiddenKind = (label: string): string => KINDS.find(([re]) => re.test(label))?.[1] ?? 'A private detail';

/** "Privacy Mirror hid 1 detail". */
export const hidSaid = (n: number): string => `Privacy Mirror hid ${n} ${n === 1 ? 'detail' : 'details'}`;
