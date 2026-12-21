// =====================================================================
//  FactPackage   (the only fact table loaded to the model)
//  One row per shipped oLPN: Data Lake history plus today's SCI upload,
//  classified by fnEnrich so both sources follow the same rules.
//
//  Columns:
//    OLPN, ShipDate, OrderID, OrderCount, KitQty, LineCount,
//    ShipToCountry, ShippingConditionRaw, ContainerSize, TransportMode,
//    RFID, FullCase, ConflictFlag, Source, FileName, FileModified,
//    ContainerFamily, Region, ShippingCondition, ConditionSource, ProductType
//
//  Roughly 2,000 rows a day, so the model stays small and fast even with
//  every attribute kept. Part numbers stay in the shipment history report.
// =====================================================================
let
    Combined = Table.Combine({History, SciUploads}),
    Enriched = fnEnrich(Combined, ContainerSizeMap, OrderTypeRules)
in
    Enriched
