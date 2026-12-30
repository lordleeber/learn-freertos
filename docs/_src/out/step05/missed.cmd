for dir in build/sim100 build/sim-btn; do
    echo "== $dir"
    grep -E '^\$[0-9]+,(19[89][0-9]|20[0-3][0-9]),' $dir/uart.log
done
