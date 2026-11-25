package main

import (
	"bytes"
	"context"
	"fmt"
	"io"
	"os"

	"danfse-service/internal/app"
	"danfse-service/internal/domain/enums"
	"danfse-service/internal/service"
)

func main() {
	os.Exit(convert(os.Stdin, os.Stdout, os.Stderr))
}

// O processo recebe um documento pelo pipe e escreve apenas o PDF em stdout.
func convert(input io.Reader, output, diagnostic io.Writer) int {
	limit := int64(service.MaxXMLInputSize)
	xml, err := io.ReadAll(io.LimitReader(input, limit+1))
	if err != nil || int64(len(xml)) > limit || len(bytes.TrimSpace(xml)) == 0 {
		fmt.Fprintln(diagnostic, "Entrada XML inválida ou maior que 5 MiB.")
		return 2
	}
	generator, err := app.NewPdfService()
	if err != nil {
		fmt.Fprintln(diagnostic, "Falha ao inicializar o gerador.")
		return 3
	}
	pdf, err := generator.Executar(context.Background(), xml, enums.VALIDA, true)
	if err != nil || !bytes.HasPrefix(pdf, []byte("%PDF-")) {
		fmt.Fprintln(diagnostic, "XML de NFS-e nacional recusado pelo gerador.")
		return 2
	}
	if _, err = output.Write(pdf); err != nil {
		return 3
	}
	return 0
}
