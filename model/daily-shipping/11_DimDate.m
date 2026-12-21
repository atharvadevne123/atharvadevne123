// =====================================================================
//  DimDate
//  After loading: Model view > mark as date table on [Date], relate
//  FactPackage[ShipDate] (many) to DimDate[Date] (one), single direction.
//  Sort WeekdayName by WeekdayNumber and MonthLabel by MonthSort.
//
//  WeekdayNumber is Monday = 1 to Sunday = 7, the same numbering as
//  WEEKDAY(date, 2) in DAX, which the same weekday measures rely on.
// =====================================================================
let
    StartDate = HistoryStartDate,
    EndDate   = Date.EndOfYear(Date.From(DateTime.LocalNow())),
    Dates     = List.Dates(StartDate, Duration.Days(EndDate - StartDate) + 1, #duration(1, 0, 0, 0)),
    Base      = Table.FromList(Dates, Splitter.SplitByNothing(), type table [Date = date]),

    Added = Table.AddColumn(Base, "Cols", each
        let d = [Date], weekStart = Date.StartOfWeek(d, Day.Monday)
        in [
            Year          = Date.Year(d),
            MonthStart    = Date.StartOfMonth(d),
            MonthLabel    = Date.ToText(d, "MMM yyyy", "en-US"),
            MonthSort     = Date.Year(d) * 100 + Date.Month(d),
            WeekStart     = weekStart,
            WeekLabel     = "Wk of " & Date.ToText(weekStart, "d MMM yyyy", "en-US"),
            WeekdayNumber = Date.DayOfWeek(d, Day.Monday) + 1,
            WeekdayName   = Date.ToText(d, "dddd", "en-US"),
            WeekdayShort  = Date.ToText(d, "ddd", "en-US"),
            IsWeekday     = Date.DayOfWeek(d, Day.Monday) < 5
        ]),
    Expanded = Table.ExpandRecordColumn(Added, "Cols",
        {"Year", "MonthStart", "MonthLabel", "MonthSort", "WeekStart", "WeekLabel",
         "WeekdayNumber", "WeekdayName", "WeekdayShort", "IsWeekday"}),
    Typed = Table.TransformColumnTypes(Expanded, {
        {"Year", Int64.Type}, {"MonthStart", type date}, {"MonthLabel", type text},
        {"MonthSort", Int64.Type}, {"WeekStart", type date}, {"WeekLabel", type text},
        {"WeekdayNumber", Int64.Type}, {"WeekdayName", type text},
        {"WeekdayShort", type text}, {"IsWeekday", type logical}})
in
    Typed
