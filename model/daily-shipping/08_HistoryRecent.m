// =====================================================================
//  HistoryRecent   (untick "Enable load")
//  Ship date and oLPN for the last few days in the Data Lake. Small and
//  cheap: SciUploads uses it to drop anything the lake already has.
//  The window is a week wider than SciLookbackDays on purpose.
// =====================================================================
let
    Since  = Date.AddDays(Date.From(DateTime.LocalNow()), -(SciLookbackDays + 7)),
    Recent = Table.SelectRows(LakeView, each [ShipDate] >= Since),
    Keys   = Table.SelectColumns(Recent, {"ShipDate", "OLPN"}),
    Typed  = Table.TransformColumnTypes(Keys, {{"ShipDate", type date}, {"OLPN", type text}})
in
    Typed
