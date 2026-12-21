// =====================================================================
//  SciUploads   (untick "Enable load")
//  Today's shipments from the SCI shipment history exports dropped into
//  SharePoint, made safe against duplicate and stray uploads.
//
//  THE DUPLICATE SAFE LOAD. All three of the options discussed, layered,
//  so nothing depends on anyone remembering anything:
//
//   1. Read only files modified in the last SciLookbackDays days.
//   2. Build packages per file, then keep each oLPN ONCE, from the newest
//      file that contains it. A second upload replaces the first instead of
//      adding to it. The same file uploaded twice counts once. A later file
//      that covers only part of the day does not lose the earlier packages.
//   3. Keep only ship dates inside the same window, so an old export
//      dropped in by mistake cannot stack on top of the lake history.
//   4. Drop every day the Data Lake already has. The lake is the system of
//      record; SCI only fills the gap since the last nightly load (or a
//      night the load failed).
//   5. Drop any oLPN the lake already has under ANY date. Guards against a
//      time zone or midnight boundary difference between the two systems.
//
//  An empty folder is fine: the report then shows the lake only.
//  Same logic as tools/daily_shipping.py load_sci_folder, which is tested.
// =====================================================================
let
    Now     = DateTime.LocalNow(),
    Cutoff  = Now - #duration(SciLookbackDays, 0, 0, 0),

    // Typed empty result, so an empty folder does not break the refresh.
    EmptyLines = #table(
        type table [ShipDate = nullable date, OLPN = nullable text, OrderID = nullable text,
                    ItemNumber = nullable text, KitQty = nullable number, ShipToCountry = nullable text,
                    ShippingCondition = nullable text, ContainerSize = nullable text, RFID = logical,
                    TransportMode = nullable text, FullCase = logical,
                    FileName = nullable text, FileModified = nullable datetime], {}),
    EmptyPackages = fnLinesToPackages(EmptyLines, {"FileName", "FileModified"}),

    // 1. Recent export files only. "~$" files are Excel lock files.
    Files   = fnSharePointFolder(SharePointSiteUrl, SciFolderPath),
    Exports = Table.SelectRows(Files, each
                  List.Contains({".csv", ".xlsx", ".xlsm"}, Text.Lower([Extension]))
                  and not Text.StartsWith([Name], "~")
                  and [Date modified] >= Cutoff),

    // 2a. Packages per file, tagged with the file they came from.
    PerFile = Table.AddColumn(Exports, "Packages", (file) =>
                  let
                      Lines  = fnSciFileToLines(file[Content], file[Extension]),
                      Named  = Table.AddColumn(Lines, "FileName", each file[Name], type text),
                      Dated  = Table.AddColumn(Named, "FileModified", each file[Date modified], type datetime)
                  in
                      fnLinesToPackages(Dated, {"FileName", "FileModified"})),
    Combined = if Table.IsEmpty(PerFile) then EmptyPackages else Table.Combine(PerFile[Packages]),

    // 2b. One row per oLPN, from the newest file. Sorting inside each group is
    // deterministic, unlike Table.Distinct after a sort.
    OtherCols = List.RemoveItems(Table.ColumnNames(Combined), {"OLPN"}),
    Newest    = Table.Group(Combined, {"OLPN"}, {{"Row", each
                    Table.First(Table.Sort(_, {{"FileModified", Order.Descending}, {"FileName", Order.Descending}})),
                    type record}}),
    OnePerOlpn = Table.ExpandRecordColumn(Newest, "Row", OtherCols),

    // 3. Recent ship dates only.
    InWindow  = Table.SelectRows(OnePerOlpn, each [ShipDate] <> null and [ShipDate] >= Date.From(Cutoff)),

    // 4 and 5. Nothing the lake already has.
    Lake      = Table.Buffer(HistoryRecent),
    LakeDays  = List.Buffer(List.Distinct(Lake[ShipDate])),
    NewDays   = Table.SelectRows(InWindow, each not List.Contains(LakeDays, [ShipDate])),
    NewOlpns  = Table.NestedJoin(NewDays, {"OLPN"}, Lake, {"OLPN"}, "InLake", JoinKind.LeftAnti),
    Clean     = Table.RemoveColumns(NewOlpns, {"InLake"}),

    Tagged    = Table.AddColumn(Clean, "Source", each "SCI upload", type text),
    Typed     = Table.TransformColumnTypes(Tagged, {
                    {"OLPN", type text}, {"ShipDate", type date}, {"OrderID", type text},
                    {"OrderCount", Int64.Type}, {"KitQty", type number}, {"LineCount", Int64.Type},
                    {"ShipToCountry", type text}, {"ShippingConditionRaw", type text},
                    {"ContainerSize", type text}, {"TransportMode", type text},
                    {"RFID", type logical}, {"FullCase", type logical}, {"ConflictFlag", type logical},
                    {"FileName", type text}, {"FileModified", type datetime}})
in
    Typed
