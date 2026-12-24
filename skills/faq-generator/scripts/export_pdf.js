// macOS Word automation. Python supplies an isolated DOCX copy and writes the receipt.
function run(args) {
    if (args.length !== 2) {
        throw new Error('Expected DOCX input and PDF output paths');
    }

    var word = Application('Microsoft Word');
    var document = null;
    try {
        word.open(Path(args[0]));
        document = word.activeDocument;
        document.saveAs({fileName: args[1], fileFormat: 'format PDF'});
    } finally {
        if (document !== null) {
            document.close({saving: 'no'});
        }
    }
}
