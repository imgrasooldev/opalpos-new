/** Turns table rows into an Excel, CSV or JSON file and downloads it. */

export type ExportValue = string | number | boolean | null | undefined;
export type ExportFormat = "xlsx" | "csv" | "json";
/** Column heading and the row's value under it. Give amounts as numbers so Excel can add them up. */
export type ExportColumn<T> = [label: string, value: (row: T) => ExportValue];

/** "12.50" from the API as a number; empty stays empty. */
export function num(value: string | number | null | undefined): number | null {
  return value === null || value === undefined || value === ""
    ? null
    : Number(value);
}

/** Cents as dollars. */
export const dollarsOf = (cents: number) => cents / 100;

const two = (n: number) => String(n).padStart(2, "0");

/** A moment as "2026-12-23 14:05" in this device's time: sorts right and Excel reads it as a date. */
export function stamp(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = new Date(iso);
  return `${dayOf(d)} ${two(d.getHours())}:${two(d.getMinutes())}`;
}

function dayOf(d: Date): string {
  return `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}`;
}

export function saveTable(
  name: string,
  format: ExportFormat,
  heads: string[],
  rows: ExportValue[][],
) {
  const blob =
    format === "xlsx"
      ? toXlsx(heads, rows)
      : format === "csv"
        ? new Blob([`\uFEFF${toCsv(heads, rows)}`], {
            type: "text/csv;charset=utf-8",
          })
        : new Blob([toJson(heads, rows)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${name}${/\d{4}-\d\d-\d\d/.test(name) ? "" : `-${dayOf(new Date())}`}.${format}`;
  link.click();
  URL.revokeObjectURL(url);
}

/** The table on paper, or as a PDF: the browser's own print window has "Save as PDF". */
export function printTable(
  title: string,
  heads: string[],
  rows: ExportValue[][],
) {
  const frame = document.createElement("iframe");
  frame.style.cssText = "position:fixed;width:0;height:0;border:0;right:0";
  document.body.append(frame);
  const page = frame.contentDocument;
  const view = frame.contentWindow;
  if (!page || !view) return frame.remove();
  page.title = title;
  const style = page.createElement("style");
  style.textContent = `
    @page { size: landscape; margin: 0.5in; }
    body { font: 11px Arial, sans-serif; color: #000; margin: 0; }
    h1 { font-size: 16px; margin: 0 0 10px; }
    table { width: 100%; border-collapse: collapse; }
    thead { display: table-header-group; }
    tr { break-inside: avoid; }
    th, td { border: 1px solid #bbb; padding: 4px 6px; text-align: left; }
    td.n { text-align: right; }`;
  page.head.append(style);
  const heading = page.createElement("h1");
  heading.textContent = title;
  const table = page.createElement("table");
  const top = table.createTHead().insertRow();
  for (const head of heads) {
    const cell = page.createElement("th");
    cell.textContent = head;
    top.append(cell);
  }
  const body = table.createTBody();
  for (const row of rows) {
    const line = body.insertRow();
    for (const value of row) {
      const cell = line.insertCell();
      cell.textContent = words(value);
      if (typeof value === "number") cell.className = "n";
    }
  }
  page.body.append(heading, table);
  view.addEventListener("afterprint", () => setTimeout(() => frame.remove()));
  view.focus();
  view.print();
}

const words = (value: ExportValue): string =>
  value === null || value === undefined
    ? ""
    : typeof value === "boolean"
      ? value
        ? "Yes"
        : "No"
      : String(value);

export function toCsv(heads: string[], rows: ExportValue[][]): string {
  const cell = (value: ExportValue) => {
    let text = words(value);
    // A customer or product named "=HYPERLINK(...)" must not run as a formula. Phone numbers are fine.
    if (
      typeof value === "string" &&
      /^[=+\-@\t\r]/.test(text) &&
      !/^[+-]?[\d\s().-]+$/.test(text)
    )
      text = `'${text}`;
    return /[",\r\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
  };
  return [heads, ...rows].map((row) => row.map(cell).join(",")).join("\r\n");
}

export function toJson(heads: string[], rows: ExportValue[][]): string {
  return JSON.stringify(
    rows.map((row) =>
      Object.fromEntries(heads.map((head, i) => [head, row[i] ?? null])),
    ),
    null,
    2,
  );
}

const xml = (text: string) =>
  text
    // Characters XML can't hold; Excel would call the file broken.
    .replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F\uFFFE\uFFFF]/g, "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");

/** 0 -> "A", 26 -> "AA" */
function letters(column: number): string {
  let name = "";
  for (let n = column + 1; n > 0; n = Math.floor((n - 1) / 26))
    name = String.fromCharCode(65 + ((n - 1) % 26)) + name;
  return name;
}

/** A one-sheet workbook: bold headings that stay on screen, numbers as numbers. */
export function toXlsx(heads: string[], rows: ExportValue[][]): Blob {
  const cell = (
    value: ExportValue,
    column: number,
    row: number,
    style = "",
  ) => {
    const at = `r="${letters(column)}${row}"${style}`;
    if (typeof value === "number" && Number.isFinite(value))
      return `<c ${at}><v>${value}</v></c>`;
    const text = words(value).slice(0, 32_767);
    return text
      ? `<c ${at} t="inlineStr"><is><t xml:space="preserve">${xml(text)}</t></is></c>`
      : "";
  };
  const widths = heads.map((head, i) => {
    let most = head.length;
    for (const row of rows) most = Math.max(most, words(row[i]).length);
    return `<col min="${i + 1}" max="${i + 1}" width="${Math.min(most, 50) + 2}" customWidth="1"/>`;
  });
  const lines = [
    `<row r="1">${heads.map((h, i) => cell(h, i, 1, ' s="1"')).join("")}</row>`,
    ...rows.map(
      (row, n) =>
        `<row r="${n + 2}">${row.map((v, i) => cell(v, i, n + 2)).join("")}</row>`,
    ),
  ];
  const head = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>';
  const main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main";
  const office =
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships";
  const pack = "http://schemas.openxmlformats.org/package/2006";
  const kind = "application/vnd.openxmlformats-officedocument.spreadsheetml";
  return zip(
    {
      "[Content_Types].xml": `${head}<Types xmlns="${pack}/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="${kind}.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="${kind}.worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="${kind}.styles+xml"/></Types>`,
      "_rels/.rels": `${head}<Relationships xmlns="${pack}/relationships"><Relationship Id="rId1" Type="${office}/officeDocument" Target="xl/workbook.xml"/></Relationships>`,
      "xl/workbook.xml": `${head}<workbook xmlns="${main}" xmlns:r="${office}"><sheets><sheet name="Sheet1" sheetId="1" r:id="rId1"/></sheets></workbook>`,
      "xl/_rels/workbook.xml.rels": `${head}<Relationships xmlns="${pack}/relationships"><Relationship Id="rId1" Type="${office}/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="${office}/styles" Target="styles.xml"/></Relationships>`,
      "xl/styles.xml": `${head}<styleSheet xmlns="${main}"><fonts count="2"><font><sz val="11"/><name val="Arial"/></font><font><b/><sz val="11"/><name val="Arial"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>`,
      "xl/worksheets/sheet1.xml": `${head}<worksheet xmlns="${main}"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols>${widths.join("")}</cols><sheetData>${lines.join("")}</sheetData></worksheet>`,
    },
    `${kind}.sheet`,
  );
}

const CRC = Array.from({ length: 256 }, (_, n) => {
  for (let i = 0; i < 8; i++) n = n & 1 ? (n >>> 1) ^ 0xedb88320 : n >>> 1;
  return n >>> 0;
});

function crc32(bytes: Uint8Array): number {
  let crc = 0xffffffff;
  for (const byte of bytes) crc = CRC[(crc ^ byte) & 0xff] ^ (crc >>> 8);
  return (crc ^ 0xffffffff) >>> 0;
}

/** Files in a zip without compression, which is all an .xlsx needs. */
function zip(files: Record<string, string>, type: string): Blob {
  const encoder = new TextEncoder();
  const parts: Uint8Array<ArrayBuffer>[] = [];
  const index: Uint8Array<ArrayBuffer>[] = [];
  let at = 0;
  for (const [path, text] of Object.entries(files)) {
    const name = encoder.encode(path);
    const data = encoder.encode(text);
    // The 26 bytes both headers share: version, flags, method, time, date, crc, sizes, name length.
    const shared = new DataView(new ArrayBuffer(26));
    shared.setUint16(0, 20, true);
    shared.setUint16(8, 0x21, true); // 1 Jan 1980, the earliest date a zip can hold
    shared.setUint32(10, crc32(data), true);
    shared.setUint32(14, data.length, true);
    shared.setUint32(18, data.length, true);
    shared.setUint16(22, name.length, true);
    const common = new Uint8Array(shared.buffer);
    const local = new Uint8Array(30);
    local.set([0x50, 0x4b, 3, 4]);
    local.set(common, 4);
    parts.push(local, name, data);
    const entry = new Uint8Array(46);
    entry.set([0x50, 0x4b, 1, 2, 20, 0]);
    entry.set(common, 6);
    new DataView(entry.buffer).setUint32(42, at, true);
    index.push(entry, name);
    at += 30 + name.length + data.length;
  }
  const count = Object.keys(files).length;
  const end = new Uint8Array(22);
  end.set([0x50, 0x4b, 5, 6]);
  const tail = new DataView(end.buffer);
  tail.setUint16(8, count, true);
  tail.setUint16(10, count, true);
  tail.setUint32(
    12,
    index.reduce((sum, part) => sum + part.length, 0),
    true,
  );
  tail.setUint32(16, at, true);
  return new Blob([...parts, ...index, end], { type });
}
