// =====================================================================
//  Parameters for the daily shipping report
//
//  Create each one as its own query: Home > Transform data > New Source >
//  Blank Query > Advanced Editor, paste ONE line below, then rename the
//  query to the name shown. Power BI turns a value with IsParameterQuery
//  metadata into a parameter, editable later under Manage Parameters.
//
//  Real site URLs and paths stay in the .pbix, not in this repository.
// =====================================================================


// ---- SharePointSiteUrl ---------------------------------------------
// The site that holds the upload folder, with no trailing slash.
"https://<tenant>.sharepoint.com/sites/<site>" meta [IsParameterQuery = true, Type = "Text", IsParameterQueryRequired = true]


// ---- SciFolderPath -------------------------------------------------
// Library and folder the SCI shipment history exports are dropped into.
// "Shared Documents" is the URL name of the default "Documents" library.
// Only files directly in this folder are read, so an Archive subfolder is safe.
"Shared Documents/Daily Shipping/SCI uploads" meta [IsParameterQuery = true, Type = "Text", IsParameterQueryRequired = true]


// ---- MappingFolderPath ---------------------------------------------
// Holds container_size_map.csv and order_type_rules.csv, so the business
// can maintain the mappings without editing the report.
"Shared Documents/Daily Shipping/Mappings" meta [IsParameterQuery = true, Type = "Text", IsParameterQueryRequired = true]


// ---- SciLookbackDays -----------------------------------------------
// SCI files modified, and SCI ship dates, older than this are ignored.
// The Data Lake owns everything older. 7 covers a long weekend plus a
// failed nightly load with room to spare.
7 meta [IsParameterQuery = true, Type = "Number", IsParameterQueryRequired = true]


// ---- HistoryStartDate ----------------------------------------------
// First ship date loaded from the Data Lake. 1 Jan 2026 covers the 2026
// benchmark check and six months of same weekday history. Once validated,
// consider a rolling window (see 07_History.m).
#date(2026, 1, 1) meta [IsParameterQuery = true, Type = "Date", IsParameterQueryRequired = true]
