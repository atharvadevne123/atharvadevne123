// =====================================================================
//  fnLinesToPackages
//  Line level rows to one row per oLPN (per extra key, such as the file).
//
//  RULES, identical to sql/daily_shipping_package.sql and
//  tools/daily_shipping.py lines_to_packages:
//    ShipDate      earliest line date
//    OrderID       the order on the lines (max if they disagree)
//    KitQty        sum of kit quantity across the lines
//    LineCount     number of part lines
//    Country, condition, container, mode: the value the lines share
//    RFID, FullCase: true when any line is
//    ConflictFlag  lines disagree on order, country, condition or container.
//                  Counted on the data quality page, never double counted.
// =====================================================================
(lines as table, optional extraKeys as list) as table =>
let
    Keys     = (extraKeys ?? {}) & {"OLPN"},
    Distinct = (values as list) as number => List.Count(List.Distinct(List.RemoveNulls(values))),

    Grouped = Table.Group(lines, Keys, {
        {"ShipDate",             each List.Min([ShipDate]),            type nullable date},
        {"OrderID",              each List.Max([OrderID]),             type nullable text},
        {"OrderCount",           each Distinct([OrderID]),             Int64.Type},
        {"KitQty",               each List.Sum([KitQty]),              type nullable number},
        {"LineCount",            each Table.RowCount(_),               Int64.Type},
        {"ShipToCountry",        each List.Max([ShipToCountry]),       type nullable text},
        {"ShippingConditionRaw", each List.Max([ShippingCondition]),   type nullable text},
        {"ContainerSize",        each List.Max([ContainerSize]),       type nullable text},
        {"TransportMode",        each List.Max([TransportMode]),       type nullable text},
        {"RFID",                 each List.AnyTrue([RFID]),            type logical},
        {"FullCase",             each List.AnyTrue([FullCase]),        type logical},
        {"ConflictFlag",         each Distinct([OrderID]) > 1
                                      or Distinct([ShipToCountry]) > 1
                                      or Distinct([ShippingCondition]) > 1
                                      or Distinct([ContainerSize]) > 1,  type logical}
    })
in
    Grouped
