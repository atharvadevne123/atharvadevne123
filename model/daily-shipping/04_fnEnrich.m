// =====================================================================
//  fnEnrich
//  Adds the report's derived columns to package level rows from either
//  source, so both are classified by exactly the same logic:
//
//    Region            Domestic (ship to country US), International, or
//                      Unknown when the country is blank
//    ShippingCondition Wet Ice, Dry Ice, Ambient. The value in the data wins;
//                      the container size map is only a fallback; else Unknown
//    ConditionSource   Data, Container map or Unknown
//    ContainerFamily   from the container size map (Box, Cooler), else Unmapped
//    ProductType       Reagents or ISP from the order prefix rules, else Unmapped
//
//  Same rules as tools/daily_shipping.py enrich. Change both together.
// =====================================================================
(packages as table, containerMap as table, orderRules as table) as table =>
let
    Domestic = {"US", "USA", "UNITED STATES", "UNITED STATES OF AMERICA"},

    // Spellings folded into the three conditions. Anything else is kept as
    // written (proper case) so it shows on the report instead of vanishing.
    Synonyms = [
        #"WET ICE" = "Wet Ice", WETICE = "Wet Ice", #"WET-ICE" = "Wet Ice",
        #"DRY ICE" = "Dry Ice", DRYICE = "Dry Ice", #"DRY-ICE" = "Dry Ice",
        AMBIENT = "Ambient", AMB = "Ambient",
        #"ROOM TEMP" = "Ambient", #"ROOM TEMPERATURE" = "Ambient"
    ],

    Upper = (v as any) as text =>
        Text.Upper(Text.Combine(List.Select(Text.Split(Text.Trim(Text.From(v ?? "")), " "), each _ <> ""), " ")),
    Condition = (v as any) as nullable text =>
        let u = Upper(v)
        in  if u = "" then null else Record.FieldOrDefault(Synonyms, u, Text.Proper(Text.Trim(Text.From(v)))),
    // "EF 6100", "ef-6100" and "EF6100" are the same container.
    ContainerKey = (v as any) as nullable text =>
        let k = Text.Upper(Text.Remove(Text.From(v ?? ""), {" ", "-"})) in if k = "" then null else k,

    // First matching prefix wins, so list longer prefixes first in the CSV.
    Rules = List.Buffer(List.Transform(
                Table.ToRecords(Table.SelectRows(orderRules, each Text.Trim(Text.From([OrderPrefix] ?? "")) <> "")),
                each [Prefix = Text.Upper(Text.Trim(Text.From([OrderPrefix]))), Type = Text.Trim(Text.From([ProductType]))])),
    TypeOf = (orderId as nullable text) as text =>
        if orderId = null then "Unmapped"
        else let hit = List.First(List.Select(Rules, (r) => Text.StartsWith(Text.Upper(orderId), r[Prefix])))
             in  if hit = null then "Unmapped" else hit[Type],

    Map = Table.Buffer(Table.Distinct(
              Table.SelectColumns(
                  Table.AddColumn(containerMap, "ContainerKey", each ContainerKey([ContainerSize]), type nullable text),
                  {"ContainerKey", "ContainerFamily", "DefaultShippingCondition"}),
              {"ContainerKey"})),

    WithKey   = Table.AddColumn(packages, "ContainerKey", each ContainerKey([ContainerSize]), type nullable text),
    Joined    = Table.NestedJoin(WithKey, {"ContainerKey"}, Map, {"ContainerKey"}, "Map", JoinKind.LeftOuter),
    Expanded  = Table.ExpandTableColumn(Joined, "Map", {"ContainerFamily", "DefaultShippingCondition"}),

    AddRegion = Table.AddColumn(Expanded, "Region", each
                    let u = Upper([ShipToCountry])
                    in  if u = "" then "Unknown" else if List.Contains(Domestic, u) then "Domestic" else "International",
                    type text),
    AddCond   = Table.AddColumn(AddRegion, "ShippingCondition", each
                    Condition([ShippingConditionRaw]) ?? Condition([DefaultShippingCondition]) ?? "Unknown", type text),
    AddSource = Table.AddColumn(AddCond, "ConditionSource", each
                    if Condition([ShippingConditionRaw]) <> null then "Data"
                    else if Condition([DefaultShippingCondition]) <> null then "Container map"
                    else "Unknown", type text),
    Family    = Table.TransformColumns(AddSource, {{"ContainerFamily", each _ ?? "Unmapped", type text}}),
    AddType   = Table.AddColumn(Family, "ProductType", each TypeOf([OrderID]), type text),
    Result    = Table.RemoveColumns(AddType, {"ContainerKey", "DefaultShippingCondition"})
in
    Result
