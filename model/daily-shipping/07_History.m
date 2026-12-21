// =====================================================================
//  History   (untick "Enable load")
//  Every shipped oLPN from the Data Lake since HistoryStartDate, one row each.
//  The lake loads nightly at midnight, so this always ends yesterday.
//
//  Once the numbers are validated, a rolling window keeps the model small
//  and still covers six months of same weekday history and month over month:
//      each [ShipDate] >= Date.AddMonths(Date.StartOfMonth(Date.From(DateTime.LocalNow())), -13)
// =====================================================================
let
    InWindow = Table.SelectRows(LakeView, each [ShipDate] >= HistoryStartDate),
    Columns  = Table.SelectColumns(InWindow, {
                   "OLPN", "ShipDate", "OrderID", "OrderCount", "KitQty", "LineCount",
                   "ShipToCountry", "ShippingConditionRaw", "ContainerSize", "TransportMode",
                   "RFID", "FullCase", "ConflictFlag"}),
    Typed    = Table.TransformColumnTypes(Columns, {
                   {"OLPN", type text}, {"ShipDate", type date}, {"OrderID", type text},
                   {"OrderCount", Int64.Type}, {"KitQty", type number}, {"LineCount", Int64.Type},
                   {"ShipToCountry", type text}, {"ShippingConditionRaw", type text},
                   {"ContainerSize", type text}, {"TransportMode", type text},
                   {"RFID", type logical}, {"FullCase", type logical}, {"ConflictFlag", type logical}}),
    Source   = Table.AddColumn(Typed, "Source", each "Data Lake", type text),
    FileName = Table.AddColumn(Source, "FileName", each null, type nullable text),
    Modified = Table.AddColumn(FileName, "FileModified", each null, type nullable datetime)
in
    Modified
