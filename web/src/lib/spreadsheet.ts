/** Reads a CSV or Excel (.xlsx) file as CSV text. Excel: the first sheet, values as stored (no formatting). */

export async function readAsCsv(file: File): Promise<string> {
  const bytes = new Uint8Array(await file.arrayBuffer());
  // Every .xlsx is a zip file ("PK").
  if (bytes[0] === 0x50 && bytes[1] === 0x4b) return xlsxToCsv(bytes);
  if (/\.xlsx?$/i.test(file.name)) {
    throw new Error(
      "This is an old Excel file. Save it as .xlsx and try again.",
    );
  }
  return new TextDecoder().decode(bytes);
}

/** Unpacked, no sheet of 5,000 rows comes near this; it stops a tiny file that unpacks to gigabytes. */
const MAX_PART = 60_000_000;

/** The files in a zip, found through the directory at its end. */
function zipReader(bytes: Uint8Array) {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  let end = bytes.length - 22;
  while (end >= 0 && view.getUint32(end, true) !== 0x06054b50) end--;
  if (end < 0) throw new Error("not a zip");
  const parts = new Map<
    string,
    { at: number; size: number; packed: boolean }
  >();
  let at = view.getUint32(end + 16, true);
  for (let i = view.getUint16(end + 10, true); i > 0; i--) {
    const nameLength = view.getUint16(at + 28, true);
    const name = new TextDecoder().decode(
      bytes.subarray(at + 46, at + 46 + nameLength),
    );
    parts.set(name, {
      at: view.getUint32(at + 42, true),
      size: view.getUint32(at + 20, true),
      packed: view.getUint16(at + 10, true) !== 0,
    });
    at +=
      46 +
      nameLength +
      view.getUint16(at + 30, true) +
      view.getUint16(at + 32, true);
  }
  return async (name: string): Promise<Document | null> => {
    const part = parts.get(name);
    if (!part) return null;
    const start =
      part.at +
      30 +
      view.getUint16(part.at + 26, true) +
      view.getUint16(part.at + 28, true);
    const data = bytes.slice(start, start + part.size);
    const text = part.packed
      ? await unpack(data)
      : new TextDecoder().decode(data);
    return new DOMParser().parseFromString(text, "application/xml");
  };
}

async function unpack(data: Uint8Array<ArrayBuffer>): Promise<string> {
  const reader = new Blob([data])
    .stream()
    .pipeThrough(new DecompressionStream("deflate-raw"))
    .getReader();
  const decoder = new TextDecoder();
  let text = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return text + decoder.decode();
    text += decoder.decode(value, { stream: true });
    if (text.length > MAX_PART) throw new Error("too big");
  }
}

/** All the text in a cell or shared string, without phonetic hints. */
function textOf(node: Element): string {
  return Array.from(node.getElementsByTagNameNS("*", "t"))
    .filter((t) => t.parentElement?.localName !== "rPh")
    .map((t) => t.textContent ?? "")
    .join("");
}

/** "C7" -> 2 */
function columnOf(ref: string): number {
  let column = 0;
  for (const ch of ref.replace(/\d+$/, "")) {
    column = column * 26 + ch.charCodeAt(0) - 64;
  }
  return column - 1;
}

/** Excel keeps 19.99 as 19.989999999999998 and long barcodes as 7.09016513954E11. */
function plainNumber(text: string): string {
  const value = Number(text);
  if (text === "" || !Number.isFinite(value)) return text;
  if (Number.isInteger(value)) return BigInt(value).toString();
  return String(Number(value.toPrecision(14)));
}

const quote = (value: string) =>
  /[",\r\n]/.test(value) ? `"${value.replaceAll('"', '""')}"` : value;

async function xlsxToCsv(bytes: Uint8Array): Promise<string> {
  try {
    const read = zipReader(bytes);
    const book = await read("xl/workbook.xml");
    const links = await read("xl/_rels/workbook.xml.rels");
    const first = book?.getElementsByTagNameNS("*", "sheet")[0];
    const id = Array.from(first?.attributes ?? []).find(
      (a) => a.localName === "id" && a.name !== "sheetId",
    )?.value;
    const target = Array.from(
      links?.getElementsByTagNameNS("*", "Relationship") ?? [],
    )
      .find((l) => l.getAttribute("Id") === id)
      ?.getAttribute("Target");
    if (!target) throw new Error("no sheet");
    const sheet = await read(
      target.startsWith("/") ? target.slice(1) : `xl/${target}`,
    );
    if (!sheet) throw new Error("no sheet");
    const shared = Array.from(
      (await read("xl/sharedStrings.xml"))?.getElementsByTagNameNS("*", "si") ??
        [],
      textOf,
    );
    const lines: string[] = [];
    for (const row of Array.from(sheet.getElementsByTagNameNS("*", "row"))) {
      const cells: string[] = [];
      for (const cell of Array.from(row.getElementsByTagNameNS("*", "c"))) {
        const ref = cell.getAttribute("r");
        const at = ref ? columnOf(ref) : cells.length;
        if (at > 500) continue;
        const kind = cell.getAttribute("t");
        const value =
          cell.getElementsByTagNameNS("*", "v")[0]?.textContent ?? "";
        while (cells.length < at) cells.push("");
        cells[at] =
          kind === "s"
            ? (shared[Number(value)] ?? "")
            : kind === "inlineStr"
              ? textOf(cell)
              : kind === "b"
                ? value === "1"
                  ? "yes"
                  : "no"
                : kind === "str" || kind === "e"
                  ? value
                  : plainNumber(value);
      }
      if (cells.some((c) => c.trim())) lines.push(cells.map(quote).join(","));
    }
    return lines.join("\r\n");
  } catch {
    throw new Error(
      "Could not read this Excel file. Save it as CSV UTF-8 and try again.",
    );
  }
}
