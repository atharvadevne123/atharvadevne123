// =====================================================================
//  LakeView   (untick "Enable load")
//  The package level view in the Data Lake: sql/daily_shipping_package.sql.
//  History and HistoryRecent both start from this query, and the filters
//  they add fold back into the SQL sent to Databricks.
//
//  Replace Source and the navigation with the same steps the existing
//  shipment history report uses, so the connection, credentials and gateway
//  settings are ones that already work. They are not kept in this repository.
//
//  If a view cannot be created in the lake, see the note at the end of
//  sql/daily_shipping_package.sql for running the SQL as a native query.
// =====================================================================
let
    Source  = Databricks.Catalogs("<server hostname>", "<http path>", [Catalog = null, Database = null, EnableAutomaticProxyDiscovery = null]),
    Catalog = Source{[Name = "<catalog>", Kind = "Database"]}[Data],
    Schema  = Catalog{[Name = "<schema>", Kind = "Schema"]}[Data],
    View    = Schema{[Name = "daily_shipping_package", Kind = "View"]}[Data]
in
    View
