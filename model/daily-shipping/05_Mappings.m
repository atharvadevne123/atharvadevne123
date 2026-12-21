// =====================================================================
//  Two small mapping queries, read from CSV files in SharePoint so the
//  business can change a mapping without anyone editing the report.
//  Starting copies are in model/daily-shipping/mappings/.
//
//  Create each as its own blank query with the name shown. Untick
//  "Enable load" on both: fnEnrich uses them, the model does not need them.
// =====================================================================


// ---- ContainerSizeMap ----------------------------------------------
// Columns: ContainerSize, ContainerFamily, DefaultShippingCondition, Notes
// DefaultShippingCondition is used ONLY when the data has no condition.
let
    Files    = fnSharePointFolder(SharePointSiteUrl, MappingFolderPath),
    Csv      = Csv.Document(Files{[Name = "container_size_map.csv"]}[Content],
                   [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Csv, [PromoteAllScalars = true]),
    Blanks   = Table.ReplaceValue(Promoted, "", null, Replacer.ReplaceValue, Table.ColumnNames(Promoted))
in
    Blanks


// ---- OrderTypeRules ------------------------------------------------
// Columns: OrderPrefix, ProductType, Notes
// e.g. a row "R,Reagents". First matching prefix wins.
let
    Files    = fnSharePointFolder(SharePointSiteUrl, MappingFolderPath),
    Csv      = Csv.Document(Files{[Name = "order_type_rules.csv"]}[Content],
                   [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Csv, [PromoteAllScalars = true]),
    Blanks   = Table.ReplaceValue(Promoted, "", null, Replacer.ReplaceValue, Table.ColumnNames(Promoted))
in
    Blanks
