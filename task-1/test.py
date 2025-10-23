import pathway as pw

table = pw.demo.range_stream(nb_rows=5)
processed = table.select(doubled=2 * pw.this.value)
pw.io.csv.write(processed, "output.csv")
pw.run()
