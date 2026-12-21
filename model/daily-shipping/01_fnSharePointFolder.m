// =====================================================================
//  fnSharePointFolder
//  Returns the files directly inside one SharePoint folder (no subfolders).
//
//  Uses SharePoint.Contents and walks the path one folder at a time. This is
//  much faster than SharePoint.Files, which lists every file on the site
//  before filtering, and it needs no gateway in the Power BI service.
//
//  Columns returned: Content, Name, Extension, Date accessed,
//  Date modified, Date created, Attributes, Folder Path.
// =====================================================================
(siteUrl as text, folderPath as text) as table =>
let
    Root     = SharePoint.Contents(siteUrl, [ApiVersion = 15]),
    Segments = List.Select(Text.Split(folderPath, "/"), each Text.Trim(_) <> ""),

    // A missing folder fails here with "The key didn't match any rows",
    // which names the problem well enough: check the path parameter.
    Folder   = List.Accumulate(Segments, Root, (current, name) => current{[Name = name]}[Content]),

    // Subfolders appear as rows whose Content is a table. Keep files only.
    Files    = Table.SelectRows(Folder, each Value.Is([Content], type binary))
in
    Files
