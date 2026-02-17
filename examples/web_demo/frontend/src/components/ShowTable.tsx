interface ShowTableProps {
  title?: string;
  headers: string[];
  rows: string[][];
}

export default function ShowTableView({ title, headers, rows }: ShowTableProps) {
  return (
    <div className="show-table">
      {title && <div className="show-table-title">{title}</div>}
      <div className="show-table-wrapper">
        <table className="show-table-content">
          <thead>
            <tr>
              {headers.map((h, i) => (
                <th key={i}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, ri) => (
              <tr key={ri}>
                {row.map((cell, ci) => (
                  <td key={ci}>{cell}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="show-table-footer">
        {rows.length} row{rows.length !== 1 ? "s" : ""}
      </div>
    </div>
  );
}
