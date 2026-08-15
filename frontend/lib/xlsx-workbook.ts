import ExcelJS from "exceljs";

export type SheetColumn = { wch: number };

export type WorkbookSheet = {
  name: string;
  rows: unknown[][];
  cols?: SheetColumn[];
  styleHeader?: boolean;
};

export type WorkbookProps = {
  title?: string;
  subject?: string;
  creator?: string;
};

function cellValue(value: unknown): ExcelJS.CellValue {
  if (value == null) return "";
  if (typeof value === "number" || typeof value === "boolean") return value;
  if (value instanceof Date) return value;
  return String(value);
}

export async function writeXlsxWorkbook(
  sheets: WorkbookSheet[],
  props?: WorkbookProps
): Promise<ArrayBuffer> {
  const workbook = new ExcelJS.Workbook();
  workbook.created = new Date();
  if (props?.title) workbook.title = props.title;
  if (props?.subject) workbook.subject = props.subject;
  if (props?.creator) workbook.creator = props.creator;

  for (const sheet of sheets) {
    const worksheet = workbook.addWorksheet(sheet.name.slice(0, 31));
    for (const row of sheet.rows) {
      worksheet.addRow((row ?? []).map(cellValue));
    }
    if (sheet.cols) {
      sheet.cols.forEach((col, index) => {
        worksheet.getColumn(index + 1).width = col.wch;
      });
    }
    if (sheet.styleHeader !== false && worksheet.rowCount > 0) {
      const header = worksheet.getRow(1);
      header.font = { bold: true, color: { argb: "FFFFFFFF" } };
      header.fill = {
        type: "pattern",
        pattern: "solid",
        fgColor: { argb: "FF366092" },
      };
      header.alignment = { horizontal: "center" };
    }
  }

  const buffer = await workbook.xlsx.writeBuffer();
  return buffer as unknown as ArrayBuffer;
}

export async function xlsxBlob(
  sheets: WorkbookSheet[],
  props?: WorkbookProps
): Promise<Blob> {
  const buffer = await writeXlsxWorkbook(sheets, props);
  return new Blob([buffer], {
    type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  });
}
