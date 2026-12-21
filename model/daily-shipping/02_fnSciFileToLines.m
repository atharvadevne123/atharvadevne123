// =====================================================================
//  fnSciFileToLines
//  One SCI shipment history export (.csv or .xlsx) to canonical line level
//  columns:
//
//    ShipDate, OLPN, OrderID, ItemNumber, KitQty, ShipToCountry,
//    ShippingCondition, ContainerSize, RFID, TransportMode, FullCase
//
//  * Report title rows above the header are skipped. The header is the first
//    row, within the first 25, containing a recognised oLPN header.
//  * Header names are matched case insensitively against ColumnMap. Keep it
//    in step with tools/daily_shipping_columns.json. CONFIRM the names against
//    a real export: the first refresh will list every header it found if a
//    required column is missing.
//  * Only ShipDate and OLPN are required. A missing optional column becomes
//    blank rather than failing the refresh.
// =====================================================================
(content as binary, extension as text) as table =>
let
    ColumnMap = {
        {"ShipDate",          {"ShipDate", "Ship Date", "Shipped Date", "Ship Date Time", "Shipped Dttm", "Actual Ship Date"}},
        {"OLPN",              {"OLPN", "oLPN", "OLPN Number", "OLPN Id", "LPN", "LPN Number", "Tc Lpn Id"}},
        {"OrderID",           {"OrderID", "Order ID", "Order", "Order Number", "Order Nbr", "Tc Order Id"}},
        {"ItemNumber",        {"ItemNumber", "Item Number", "Item", "Item Id", "Part Number", "Part"}},
        {"KitQty",            {"KitQty", "Kit Quantity", "Kit Qty", "Kits", "Shipped Kits"}},
        {"ShipToCountry",     {"ShipToCountry", "Ship To Country", "Ship to Country Code", "Destination Country", "Country"}},
        {"ShippingCondition", {"ShippingCondition", "ShippingConditionRaw", "Shipping Condition", "Ship Condition", "Storage Condition"}},
        {"ContainerSize",     {"ContainerSize", "Container Size", "Container Type", "Box Size", "Carton Type"}},
        {"RFID",              {"RFID", "RFID Flag", "Is RFID"}},
        {"TransportMode",     {"TransportMode", "Transport Mode", "Mode", "Ship Via Mode", "Mode Of Transport"}},
        {"FullCase",          {"FullCase", "Full Case", "Full Case Flag", "Is Full Case"}}
    },
    Required = {"ShipDate", "OLPN"},

    // ---- helpers ----------------------------------------------------
    Norm = (v as any) as text =>
        Text.Upper(Text.Combine(
            List.Select(Text.SplitAny(Text.Trim(Text.From(v ?? "")), " #(tab)#(cr)#(lf)"), each _ <> ""), " ")),
    AsText = (v as any) as nullable text =>
        let t = Text.Trim(Text.From(v ?? "", "en-US")) in if t = "" then null else t,
    // Undo Excel writing 12345 as 12345.0 so ids match the Data Lake.
    AsId = (v as any) as nullable text =>
        let t = AsText(v)
        in  if t <> null and Text.EndsWith(t, ".0") and (try Number.From(t, "en-US") is number otherwise false)
            then Text.BeforeDelimiter(t, ".") else t,
    AsFlag = (v as any) as logical =>
        List.Contains({"Y", "YES", "TRUE", "T", "1", "X"}, Norm(v)),

    // ---- read the sheet or the CSV ---------------------------------
    // Columns = 80 because title rows have fewer fields than the data;
    // without it the CSV reader can size the table from the first line.
    Raw =
        if Text.Lower(extension) = ".csv" then
            Csv.Document(content, [Delimiter = ",", Columns = 80, Encoding = 65001, QuoteStyle = QuoteStyle.Csv])
        else
            Table.SelectRows(Excel.Workbook(content, null, true), each [Kind] = "Sheet"){0}[Data],

    // ---- find the header row ----------------------------------------
    OlpnNames   = List.Transform(List.Select(ColumnMap, each _{0} = "OLPN"){0}{1}, Norm),
    FirstRows   = Table.ToRows(Table.FirstN(Raw, 25)),
    HeaderIndex = List.PositionOf(
                      List.Transform(FirstRows, (row) => List.ContainsAny(List.Transform(row, Norm), OlpnNames)),
                      true),
    Body        = if HeaderIndex < 0
                  then error Error.Record("SCI file", "No oLPN header in the first 25 rows. Add the file's header name to ColumnMap.")
                  else Table.Skip(Raw, HeaderIndex),
    Promoted    = Table.PromoteHeaders(Body, [PromoteAllScalars = true]),
    Renamed     = Table.TransformColumnNames(Promoted, Norm),
    Headers     = Table.ColumnNames(Renamed),

    // ---- map to canonical columns -----------------------------------
    Found   = List.Transform(ColumnMap, (m) =>
                  {m{0}, List.First(List.Select(List.Transform(m{1}, Norm), each List.Contains(Headers, _)))}),
    Missing = List.Select(Found, each _{1} = null and List.Contains(Required, _{0})),
    Rows    = Table.RowCount(Renamed),
    Mapped  =
        if not List.IsEmpty(Missing) then
            error Error.Record("SCI file",
                "Required column(s) not found: " & Text.Combine(List.Transform(Missing, each _{0}), ", ")
                & ". Headers in the file: " & Text.Combine(List.Select(Headers, each not Text.StartsWith(_, "COLUMN")), ", "))
        else
            Table.FromColumns(
                List.Transform(Found, each if _{1} = null then List.Repeat({null}, Rows) else Table.Column(Renamed, _{1})),
                List.Transform(Found, each _{0})),

    // ---- clean and type ---------------------------------------------
    Typed = Table.TransformColumns(Mapped, {
        {"ShipDate",          each try Date.From(DateTime.From(_, "en-US")) otherwise null, type nullable date},
        {"OLPN",              AsId,   type nullable text},
        {"OrderID",           AsId,   type nullable text},
        {"ItemNumber",        AsId,   type nullable text},
        {"KitQty",            each try Number.From(_, "en-US") otherwise null, type nullable number},
        {"ShipToCountry",     AsText, type nullable text},
        {"ShippingCondition", AsText, type nullable text},
        {"ContainerSize",     AsText, type nullable text},
        {"TransportMode",     AsText, type nullable text},
        {"RFID",              AsFlag, type logical},
        {"FullCase",          AsFlag, type logical}
    }),
    // Footer and blank rows have no oLPN.
    Lines = Table.SelectRows(Typed, each [OLPN] <> null)
in
    Lines
